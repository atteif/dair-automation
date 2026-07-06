"""
Tâche: Merger une Merge Request dans GitLab.
"""

from ..common import Logger
from ..common.exceptions import GitLabError
import time


def merge_merge_request(gitlab_client, project_id, mr_iid, 
                        release_id, max_retries=3, retry_delay=5):
    """
    Merge une MR avec retry en cas de pipeline CI en cours.
    
    Args:
        gitlab_client: Client GitLab
        project_id (str): ID du projet
        mr_iid (int): IID de la Merge Request
        release_id (str): ID de la release
        max_retries (int): Nombre max de tentatives
        retry_delay (int): Délai entre les tentatives (sec)
        
    Returns:
        dict: Résultat du merge
    """
    logger = Logger("merge_mr")
    
    commit_message = "chore: auto-deploy via dai-release [release-{}]".format(
        release_id
    )
    
    logger.info("Merge de la MR !{} ...", mr_iid)
    
    for attempt in range(1, max_retries + 1):
        try:
            result = gitlab_client.merge_merge_request(
                project=project_id,
                mr_iid=mr_iid,
                squash=True,
                merge_commit_message=commit_message
            )
            
            logger.success("MR !{} mergée avec succès (tentative {}/{})",
                          mr_iid, attempt, max_retries)
            return result
            
        except GitLabError as e:
            if '405' in str(e) or 'not mergeable' in str(e).lower():
                if attempt < max_retries:
                    logger.warning(
                        "MR pas encore mergeable (tentative {}/{}), "
                        "retry dans {}s...",
                        attempt, max_retries, retry_delay
                    )
                    time.sleep(retry_delay)
                else:
                    logger.error(
                        "MR !{} non mergeable après {} tentatives",
                        mr_iid, max_retries
                    )
                    raise
            else:
                raise


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    from .client import GitLabClient
    
    gitlab_servers = configuration_api.searchByTypeAndTitle(
        "gitlab.Server", "GitLab Server"
    )
    client = GitLabClient.from_dai_server(gitlab_servers[0])
    
    result = merge_merge_request(
        gitlab_client=client,
        project_id=release_variables['gitlabProjectId'],
        mr_iid=release_variables['mergeRequestIid'],
        release_id=str(release_variables.get('releaseId', 'unknown'))
    )
    
    return {'mergeResult': 'success'}