"""
Tâche: Synchroniser une Application ArgoCD (pour les envs sans autoSync).
"""

from ..common import Logger
from ..common.exceptions import ArgoCDError


def sync_application(argocd_client, app_name, env_config,
                     revision="main", dry_run=False):
    """
    Lance un sync sur une application ArgoCD.
    Skip si l'environnement est en autoSync.
    
    Args:
        argocd_client: Client ArgoCD
        app_name (str): Nom de l'application
        env_config (dict): Config de l'environnement
        revision (str): Révision Git à synchroniser
        dry_run (bool): Mode simulation
        
    Returns:
        dict: Résultat du sync
    """
    logger = Logger("sync_application")
    env_name = env_config['name']
    
    # Skip si autoSync activé
    if env_config.get('autoSync', False):
        logger.info(
            "⏭️  {} - AutoSync activé, le sync est automatique", env_name
        )
        return {
            'env': env_name,
            'app_name': app_name,
            'action': 'skipped_auto_sync',
            'message': 'AutoSync is enabled'
        }
    
    if dry_run:
        logger.info("🔍 DRY RUN - Sync simulé pour {}", app_name)
        return {
            'env': env_name,
            'app_name': app_name,
            'action': 'dry_run'
        }
    
    logger.info("🔄 Lancement du sync pour {} ({})", app_name, env_name)
    
    try:
        prune = env_config.get('prune', False)
        
        result = argocd_client.sync_application(
            app_name=app_name,
            revision=revision,
            prune=prune,
            dry_run=False,
            strategy='apply'
        )
        
        logger.success("Sync initié pour {} (prune={})", app_name, prune)
        
        return {
            'env': env_name,
            'app_name': app_name,
            'action': 'synced',
            'result': result
        }
        
    except ArgoCDError as e:
        logger.error("Erreur sync {}: {}", app_name, str(e))
        return {
            'env': env_name,
            'app_name': app_name,
            'action': 'error',
            'error': str(e)
        }


def sync_all_applications(argocd_clients, app_names_by_env, 
                           env_configs, dry_run=False):
    """
    Synchronise toutes les applications.
    
    Args:
        argocd_clients (dict): {env_name: ArgoCDClient}
        app_names_by_env (dict): {env_name: app_name}
        env_configs (dict): {env_name: env_config}
        dry_run (bool): Mode simulation
        
    Returns:
        dict: {env_name: sync_result}
    """
    logger = Logger("sync_all")
    logger.section("Synchronisation des Applications ArgoCD")
    
    results = {}
    
    for env_name, app_name in app_names_by_env.items():
        client = argocd_clients.get(env_name)
        env_config = env_configs.get(env_name, {})
        
        if not client:
            logger.error("Pas de client ArgoCD pour: {}", env_name)
            results[env_name] = {
                'action': 'error',
                'error': 'No client'
            }
            continue
        
        results[env_name] = sync_application(
            argocd_client=client,
            app_name=app_name,
            env_config=env_config,
            dry_run=dry_run
        )
    
    return results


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
    
    argocd_clients = {}
    app_names = {}
    env_configs = {}
    
    for env in environments:
        if env['name'] in target_envs:
            env_name = env['name']
            env_configs[env_name] = env
            app_names[env_name] = "{}-{}".format(component_name, env_name)
            
            servers = configuration_api.searchByTypeAndTitle(
                "argocd.Server", env['argocdServer']
            )
            if servers:
                argocd_clients[env_name] = ArgoCDClient.from_dai_server(
                    servers[0]
                )
    
    results = sync_all_applications(
        argocd_clients=argocd_clients,
        app_names_by_env=app_names,
        env_configs=env_configs,
        dry_run=dry_run
    )
    
    return {'syncResults': results}