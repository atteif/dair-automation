"""
Tâche: Rollback d'une application ArgoCD.
"""

from ..common import Logger
from ..common.exceptions import ArgoCDError


def rollback_application(argocd_client, app_name, rollback_tag=None,
                          rollback_revision_id=None):
    """
    Effectue un rollback d'une application ArgoCD.
    
    Deux modes:
    1. Par tag d'image: met à jour le paramètre helm image.tag
    2. Par revision ID: utilise le rollback natif ArgoCD
    
    Args:
        argocd_client: Client ArgoCD
        app_name (str): Nom de l'application
        rollback_tag (str): Tag d'image vers lequel rollback
        rollback_revision_id (int): ID de révision ArgoCD
        
    Returns:
        dict: Résultat du rollback
    """
    logger = Logger("rollback")
    
    logger.section("ROLLBACK: {}".format(app_name))
    
    if rollback_tag:
        return _rollback_by_tag(argocd_client, app_name, rollback_tag, logger)
    elif rollback_revision_id:
        return _rollback_by_revision(
            argocd_client, app_name, rollback_revision_id, logger
        )
    else:
        return _rollback_to_previous(argocd_client, app_name, logger)


def _rollback_by_tag(argocd_client, app_name, tag, logger):
    """Rollback en changeant le tag d'image."""
    logger.info("Mode: Rollback par tag d'image -> {}", tag)
    
    try:
        # Récupérer l'app actuelle
        app = argocd_client.get_application(app_name)
        
        # Modifier le paramètre helm
        spec = app.get('spec', {})
        source = spec.get('source', {})
        helm = source.get('helm', {})
        parameters = helm.get('parameters', [])
        
        # Mettre à jour image.tag
        tag_found = False
        for param in parameters:
            if param.get('name') == 'image.tag':
                old_tag = param.get('value', 'unknown')
                param['value'] = tag
                tag_found = True
                logger.info("  image.tag: {} -> {}", old_tag, tag)
                break
        
        if not tag_found:
            parameters.append({'name': 'image.tag', 'value': tag})
            logger.info("  image.tag ajouté: {}", tag)
        
        helm['parameters'] = parameters
        source['helm'] = helm
        spec['source'] = source
        app['spec'] = spec
        
        # Update + Sync
        argocd_client.update_application(app_name, app)
        argocd_client.sync_application(app_name, prune=False)
        
        logger.success("Rollback initié: {} -> tag {}", app_name, tag)
        
        return {
            'action': 'rollback_by_tag',
            'app_name': app_name,
            'rollback_tag': tag,
            'previous_tag': old_tag if tag_found else 'unknown',
            'success': True
        }
        
    except ArgoCDError as e:
        logger.error("Erreur rollback: {}", str(e))
        return {
            'action': 'rollback_by_tag',
            'app_name': app_name,
            'success': False,
            'error': str(e)
        }


def _rollback_by_revision(argocd_client, app_name, revision_id, logger):
    """Rollback vers une révision ArgoCD spécifique."""
    logger.info("Mode: Rollback par révision ID -> {}", revision_id)
    
    try:
        result = argocd_client._request(
            'POST',
            '/applications/{}/rollback'.format(app_name),
            data={'id': revision_id}
        )
        
        logger.success("Rollback initié vers revision {}", revision_id)
        
        return {
            'action': 'rollback_by_revision',
            'app_name': app_name,
            'revision_id': revision_id,
            'success': True
        }
        
    except ArgoCDError as e:
        logger.error("Erreur rollback: {}", str(e))
        return {
            'action': 'rollback_by_revision',
            'app_name': app_name,
            'success': False,
            'error': str(e)
        }


def _rollback_to_previous(argocd_client, app_name, logger):
    """Rollback vers la révision précédente (N-1)."""
    logger.info("Mode: Rollback vers la révision précédente")
    
    try:
        history = argocd_client.get_application_history(app_name)
        
        if len(history) < 2:
            logger.error("Pas assez d'historique pour rollback ({})",
                        len(history))
            return {
                'action': 'rollback_to_previous',
                'app_name': app_name,
                'success': False,
                'error': 'Not enough history'
            }
        
        # Avant-dernière révision
        previous = history[-2]
        revision_id = previous.get('id')
        
        logger.info("  Révision précédente: {} (rev: {})",
                    revision_id, previous.get('revision', 'N/A'))
        
        return _rollback_by_revision(
            argocd_client, app_name, revision_id, logger
        )
        
    except ArgoCDError as e:
        logger.error("Erreur: {}", str(e))
        return {
            'action': 'rollback_to_previous',
            'app_name': app_name,
            'success': False,
            'error': str(e)
        }


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    from ..common import YamlParser
    from .client import ArgoCDClient
    
    if not release_variables.get('performRollback', False):
        return {'rollbackResults': 'skipped'}
    
    environments = YamlParser.extract_environments(
        release_variables['environmentsYaml']
    )
    component_name = release_variables['componentName']
    rollback_tag = release_variables.get('rollbackToTag', '')
    
    results = {}
    
    for env in environments:
        if env['name'] not in release_variables['targetEnvironments']:
            continue
        
        app_name = "{}-{}".format(component_name, env['name'])
        servers = configuration_api.searchByTypeAndTitle(
            "argocd.Server", env['argocdServer']
        )
        
        if servers:
            client = ArgoCDClient.from_dai_server(servers[0])
            results[env['name']] = rollback_application(
                argocd_client=client,
                app_name=app_name,
                rollback_tag=rollback_tag if rollback_tag else None
            )
    
    return {'rollbackResults': results}