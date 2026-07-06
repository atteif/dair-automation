"""
Tâche: Créer ou mettre à jour une Application ArgoCD.
"""

from ..common import Logger
from ..common.exceptions import ArgoCDError


def create_or_update_application(argocd_client, app_name, app_spec, 
                                  dry_run=False):
    """
    Crée ou met à jour une application ArgoCD (upsert).
    
    Args:
        argocd_client: Client ArgoCD
        app_name (str): Nom de l'application
        app_spec (dict): Spécification de l'application
        dry_run (bool): Mode simulation
        
    Returns:
        dict: {
            'action': 'created' | 'updated' | 'dry_run',
            'app_name': str,
            'app_spec': dict
        }
    """
    logger = Logger("create_application")
    
    logger.info("Traitement de l'application: {}", app_name)
    
    if dry_run:
        logger.info("  DRY RUN - Aucune action effectuée")
        from ..common import YamlParser
        logger.info("  Spec:\n{}", YamlParser.dump(app_spec))
        return {
            'action': 'dry_run',
            'app_name': app_name,
            'app_spec': app_spec
        }
    
    # Vérifier si l'application existe déjà
    exists = argocd_client.application_exists(app_name)
    
    try:
        if exists:
            logger.info("  Application existante, mise à jour...")
            
            # Récupérer le resourceVersion pour l'update
            current_app = argocd_client.get_application(app_name)
            resource_version = (
                current_app
                .get('metadata', {})
                .get('resourceVersion', '')
            )
            
            if resource_version:
                app_spec['metadata']['resourceVersion'] = resource_version
            
            argocd_client.update_application(app_name, app_spec)
            logger.success("  Application mise à jour: {}", app_name)
            action = 'updated'
        else:
            logger.info("  Nouvelle application, création...")
            argocd_client.create_application(app_spec)
            logger.success("  Application créée: {}", app_name)
            action = 'created'
        
        return {
            'action': action,
            'app_name': app_name,
            'app_spec': app_spec
        }
        
    except ArgoCDError as e:
        logger.error("  Erreur pour {}: {}", app_name, str(e))
        raise


def create_applications_batch(argocd_clients, app_specs_by_env, 
                               dry_run=False):
    """
    Crée/met à jour plusieurs applications ArgoCD en batch.
    
    Args:
        argocd_clients (dict): {env_name: ArgoCDClient}
        app_specs_by_env (dict): {env_name: app_spec}
        dry_run (bool): Mode simulation
        
    Returns:
        dict: {env_name: result_dict}
    """
    logger = Logger("create_applications_batch")
    logger.section("Création/Mise à jour des Applications ArgoCD")
    
    results = {}
    
    for env_name, app_spec in app_specs_by_env.items():
        app_name = app_spec['metadata']['name']
        client = argocd_clients.get(env_name)
        
        if not client:
            logger.error("Pas de client ArgoCD pour l'env: {}", env_name)
            results[env_name] = {
                'action': 'error',
                'app_name': app_name,
                'error': 'No ArgoCD client configured'
            }
            continue
        
        try:
            result = create_or_update_application(
                argocd_client=client,
                app_name=app_name,
                app_spec=app_spec,
                dry_run=dry_run
            )
            results[env_name] = result
        except ArgoCDError as e:
            results[env_name] = {
                'action': 'error',
                'app_name': app_name,
                'error': str(e)
            }
    
    # Résumé
    logger.subsection("Résumé des créations")
    for env_name, result in results.items():
        icon = "✅" if result['action'] != 'error' else "❌"
        logger.info("  {} {} : {} ({})",
                    icon, env_name, result['app_name'], result['action'])
    
    return results


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    from ..common import YamlParser
    from .client import ArgoCDClient
    
    environments = YamlParser.extract_environments(
        release_variables['environmentsYaml']
    )
    app_specs = release_variables['argocdAppSpecs']
    dry_run = release_variables.get('dryRun', False)
    
    # Construire les clients ArgoCD pour chaque environnement
    argocd_clients = {}
    for env in environments:
        env_name = env['name']
        if env_name in release_variables['targetEnvironments']:
            server_name = env['argocdServer']
            servers = configuration_api.searchByTypeAndTitle(
                "argocd.Server", server_name
            )
            if servers:
                argocd_clients[env_name] = ArgoCDClient.from_dai_server(
                    servers[0]
                )
    
    results = create_applications_batch(
        argocd_clients=argocd_clients,
        app_specs_by_env=app_specs,
        dry_run=dry_run
    )
    
    return {'argocdCreateResults': results}