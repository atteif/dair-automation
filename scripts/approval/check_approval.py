"""
Tâche: Vérifier si une approbation est nécessaire.
"""

from ..common import Logger, YamlParser


def check_approval_required(environments_yaml, target_environments):
    """
    Détermine si une approbation manuelle est requise.
    
    Args:
        environments_yaml (str): Contenu de environments.yaml
        target_environments (list[str]): Environnements cibles
        
    Returns:
        dict: {
            'needs_approval': bool,
            'approval_envs': list[str],
            'auto_envs': list[str]
        }
    """
    logger = Logger("check_approval")
    
    environments = YamlParser.extract_environments(environments_yaml)
    
    approval_envs = []
    auto_envs = []
    
    for env in environments:
        if env['name'] not in target_environments:
            continue
        
        if env.get('approvalRequired', False):
            approval_envs.append(env['name'])
        else:
            auto_envs.append(env['name'])
    
    needs_approval = len(approval_envs) > 0
    
    if needs_approval:
        logger.warning(
            "🔐 Approbation requise pour: {}", approval_envs
        )
    else:
        logger.success("Aucune approbation requise")
    
    if auto_envs:
        logger.info("Déploiement automatique sur: {}", auto_envs)
    
    return {
        'needs_approval': needs_approval,
        'approval_envs': approval_envs,
        'auto_envs': auto_envs
    }


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    result = check_approval_required(
        environments_yaml=release_variables['environmentsYaml'],
        target_environments=release_variables['targetEnvironments']
    )
    
    return {
        'needsApproval': result['needs_approval'],
        'approvalEnvs': result['approval_envs'],
        'autoEnvs': result['auto_envs']
    }