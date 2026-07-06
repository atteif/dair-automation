"""
Tâche: Créer une branche de release dans GitLab.
"""

from ..common import Logger
from ..common.exceptions import GitLabError


def create_release_branch(gitlab_client, project_id, component_name,
                          image_tag, release_id, source_branch="main"):
    """
    Crée une branche de release pour les modifications GitOps.
    
    Args:
        gitlab_client: Client GitLab
        project_id (str): ID du projet
        component_name (str): Nom du composant
        image_tag (str): Tag de l'image
        release_id (str): ID de la release DAI
        source_branch (str): Branche source
        
    Returns:
        str: Nom de la branche créée
    """
    logger = Logger("create_branch")
    
    branch_name = "release/{}-{}-{}".format(
        component_name, image_tag, release_id
    )
    
    logger.info("Création de la branche: {}", branch_name)
    logger.info("Source: {}", source_branch)
    
    try:
        gitlab_client.create_branch(
            project=project_id,
            branch_name=branch_name,
            source_branch=source_branch
        )
        logger.success("Branche créée: {}", branch_name)
    except GitLabError as e:
        if '409' in str(e) or 'already exists' in str(e).lower():
            logger.warning("Branche existe déjà: {}", branch_name)
        else:
            raise
    
    return branch_name


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    from .client import GitLabClient
    
    gitlab_servers = configuration_api.searchByTypeAndTitle(
        "gitlab.Server", "GitLab Server"
    )
    client = GitLabClient.from_dai_server(gitlab_servers[0])
    
    branch_name = create_release_branch(
        gitlab_client=client,
        project_id=release_variables['gitlabProjectId'],
        component_name=release_variables['componentName'],
        image_tag=release_variables['imageTag'],
        release_id=str(release_variables.get('releaseId', 'unknown'))
    )
    
    return {'releaseBranch': branch_name}