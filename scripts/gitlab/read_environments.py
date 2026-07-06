"""
Tâche: Lire le catalogue des environnements depuis GitLab.
"""

from ..common import Logger, YamlParser
from ..common.exceptions import GitLabError
from .client import GitLabClient


def read_environments(gitlab_client, project_id, branch="main",
                      file_path="config/environments.yaml"):
    """
    Lit et parse le fichier environments.yaml depuis GitLab.
    
    Args:
        gitlab_client (GitLabClient): Client GitLab initialisé
        project_id (str): ID ou chemin du projet GitLab
        branch (str): Branche à lire
        file_path (str): Chemin du fichier dans le repo
        
    Returns:
        tuple: (raw_content, parsed_environments_list)
    """
    logger = Logger("read_environments")
    
    logger.section("Lecture du catalogue des environnements")
    logger.info("Fichier: {}", file_path)
    
    try:
        raw_content = gitlab_client.get_file_content(
            project=project_id,
            file_path=file_path,
            branch=branch
        )
    except GitLabError as e:
        logger.error("Impossible de lire {}: {}", file_path, str(e))
        raise
    
    environments = YamlParser.extract_environments(raw_content)
    
    logger.success("{} environnement(s) trouvé(s):", len(environments))
    for env in environments:
        sync_mode = "AutoSync" if env.get('autoSync', False) else "Manuel"
        approval = "Approval requis" if env.get('approvalRequired', False) else "Auto"
        logger.info(
            "  - {} ({}) | {} | {}",
            env.get('displayName', env['name']),
            env['name'],
            sync_mode,
            approval
        )
    
    return raw_content, environments


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    gitlab_servers = configuration_api.searchByTypeAndTitle(
        "gitlab.Server", "GitLab Server"
    )
    client = GitLabClient.from_dai_server(gitlab_servers[0])
    project_id = release_variables.get('gitlabProjectId', 'devops/gitops-repo')
    
    raw_content, environments = read_environments(
        gitlab_client=client,
        project_id=project_id
    )
    
    return {
        'environmentsYaml': raw_content,
        'environmentsList': [e['name'] for e in environments]
    }