"""
Tâche: Attendre que les applications ArgoCD soient synchronisées et healthy.
"""

import time
from ..common import Logger
from ..common.exceptions import ArgoCDError, TimeoutError as DeployTimeoutError


def wait_for_sync(argocd_client, app_name, timeout=300, 
                  poll_interval=15):
    """
    Attend qu'une application ArgoCD soit Synced + Healthy.
    
    Args:
        argocd_client: Client ArgoCD
        app_name (str): Nom de l'application
        timeout (int): Timeout en secondes
        poll_interval (int): Intervalle de polling en secondes
        
    Returns:
        dict: {
            'success': bool,
            'final_status': dict,
            'elapsed_seconds': int,
            'history': list[dict]
        }
    """
    logger = Logger("wait_for_sync")
    
    logger.info("⏳ Attente sync+health pour: {} (timeout: {}s)", 
                app_name, timeout)
    
    elapsed = 0
    status_history = []
    
    while elapsed < timeout:
        try:
            status = argocd_client.get_application_status(app_name)
            
            sync_status = status['sync_status']
            health_status = status['health_status']
            operation = status.get('operation_phase', 'N/A')
            
            status_entry = {
                'elapsed': elapsed,
                'sync': sync_status,
                'health': health_status,
                'operation': operation
            }
            status_history.append(status_entry)
            
            # Déterminer l'icône
            if sync_status == 'Synced' and health_status == 'Healthy':
                icon = '✅'
            elif health_status == 'Degraded':
                icon = '❌'
            elif health_status == 'Progressing':
                icon = '🔄'
            else:
                icon = '⏳'
            
            logger.info(
                "  {} [{:>3}/{}s] Sync: {:<12} Health: {:<12} Op: {}",
                icon, elapsed, timeout,
                sync_status, health_status, operation
            )
            
            # Conditions de sortie
            if sync_status == 'Synced' and health_status == 'Healthy':
                logger.success(
                    "{} est synchronisé et healthy! ({}s)", 
                    app_name, elapsed
                )
                return {
                    'success': True,
                    'final_status': status,
                    'elapsed_seconds': elapsed,
                    'history': status_history
                }
            
            if health_status == 'Degraded':
                logger.error(
                    "{} est DEGRADED: {}",
                    app_name,
                    status.get('health_message', 'Unknown reason')
                )
                
                # Afficher les ressources en erreur
                _log_failed_resources(logger, status.get('resources', []))
                
                return {
                    'success': False,
                    'final_status': status,
                    'elapsed_seconds': elapsed,
                    'history': status_history,
                    'error': 'Application is Degraded'
                }
            
            if operation == 'Failed':
                logger.error("{} - Opération de sync échouée", app_name)
                return {
                    'success': False,
                    'final_status': status,
                    'elapsed_seconds': elapsed,
                    'history': status_history,
                    'error': 'Sync operation failed'
                }
            
        except ArgoCDError as e:
            logger.warning(
                "  ⚠️  [{}/{}s] Erreur polling: {}", 
                elapsed, timeout, str(e)
            )
        
        time.sleep(poll_interval)
        elapsed += poll_interval
    
    # Timeout
    logger.error("⏰ Timeout après {}s pour {}", timeout, app_name)
    
    return {
        'success': False,
        'final_status': status_history[-1] if status_history else {},
        'elapsed_seconds': elapsed,
        'history': status_history,
        'error': 'Timeout after {}s'.format(timeout)
    }


def _log_failed_resources(logger, resources):
    """Affiche les ressources en erreur."""
    failed = [r for r in resources if r.get('health') not in ('Healthy', '')]
    
    if failed:
        logger.info("  Ressources en erreur:")
        for res in failed:
            logger.info(
                "    ❌ {}/{} ({}) - {} : {}",
                res.get('kind', ''),
                res.get('name', ''),
                res.get('namespace', ''),
                res.get('health', 'Unknown'),
                res.get('message', '')
            )


def wait_for_all_applications(argocd_clients, app_names_by_env,
                               timeout=300, poll_interval=15):
    """
    Attend la synchronisation de toutes les applications.
    
    Args:
        argocd_clients (dict): {env_name: ArgoCDClient}
        app_names_by_env (dict): {env_name: app_name}
        timeout (int): Timeout par application
        poll_interval (int): Intervalle de polling
        
    Returns:
        dict: {env_name: wait_result}
    """
    logger = Logger("wait_for_all")
    logger.section("Attente de synchronisation de toutes les applications")
    
    results = {}
    all_success = True
    
    for env_name, app_name in app_names_by_env.items():
        client = argocd_clients.get(env_name)
        
        if not client:
            results[env_name] = {
                'success': False,
                'error': 'No ArgoCD client'
            }
            all_success = False
            continue
        
        logger.subsection("Environnement: {}".format(env_name))
        
        result = wait_for_sync(
            argocd_client=client,
            app_name=app_name,
            timeout=timeout,
            poll_interval=poll_interval
        )
        
        results[env_name] = result
        if not result['success']:
            all_success = False
    
    # Résumé final
    logger.subsection("Résumé de la synchronisation")
    for env_name, result in results.items():
        icon = "✅" if result['success'] else "❌"
        elapsed = result.get('elapsed_seconds', 'N/A')
        error = result.get('error', '')
        logger.info(
            "  {} {} : {}s {}",
            icon, env_name, elapsed,
            "- " + error if error else ""
        )
    
    return results, all_success


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    from ..common import YamlParser
    from .client import ArgoCDClient
    
    environments = YamlParser.extract_environments(
        release_variables['environmentsYaml']
    )
    component_name = release_variables['componentName']
    target_envs = release_variables['targetEnvironments']
    dry_run = release_variables.get('dryRun', False)
    
    if dry_run:
        return {'waitResults': {}, 'allHealthy': True}
    
    argocd_clients = {}
    app_names = {}
    
    for env in environments:
        if env['name'] in target_envs:
            env_name = env['name']
            app_names[env_name] = "{}-{}".format(component_name, env_name)
            servers = configuration_api.searchByTypeAndTitle(
                "argocd.Server", env['argocdServer']
            )
            if servers:
                argocd_clients[env_name] = ArgoCDClient.from_dai_server(
                    servers[0]
                )
    
    results, all_success = wait_for_all_applications(
        argocd_clients=argocd_clients,
        app_names_by_env=app_names,
        timeout=300,
        poll_interval=15
    )
    
    return {
        'waitResults': results,
        'allHealthy': all_success
    }