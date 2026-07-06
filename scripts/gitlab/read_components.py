"""
Tâche: Lire le catalogue des composants depuis GitLab.
"""

from ..common import Logger, YamlParser
from ..common.exceptions import GitLabError
from .client import GitLabClient


def read_components(gitlab_client, project_id, branch="main",
                    file_path="config/components.yaml"):
    """
    Lit et parse le fichier components.yaml depuis GitLab.
    
    Args:
        gitlab_client (GitLabClient): Client GitLab initialisé
        project_id (str): ID ou chemin du projet GitLab
        branch (str): Branche à lire
        file_path (str): Chemin du fichier dans le repo
        
    Returns:
        tuple: (raw_content, parsed_components_list)
    """
    logger = Logger("read_components")
    
    logger.section("Lecture du catalogue des composants")
    logger.info("Projet: {}", project_id)
    logger.info("Branche: {}", branch)
    logger.info("Fichier: {}", file_path)
    
    # Récupérer le contenu brut
    try:
        raw_content = gitlab_client.get_file_content(
            project=project_id,
            file_path=file_path,
            branch=branch
        )
    except GitLabError as e:
        logger.error("Impossible de lire {}: {}", file_path, str(e))
        raise
    
    # Parser le YAML
    components = YamlParser.extract_components(raw_content)
    
    # Afficher le résumé
    logger.success("{} composant(s) trouvé(s):", len(components))
    for comp in components:
        logger.info(
            "  - {} ({}) - {}",
            comp.get('displayName', comp['name']),
            comp['name'],
            comp.get('description', 'N/A')
        )
    
    return raw_content, components


# =============================================================
# Point d'entrée pour Digital.ai Release ScriptTask
# =============================================================
def run_in_dai(release_variables, configuration_api):
    """
    Point d'entrée quand exécuté comme ScriptTask dans DAI Release.
    
    Args:
        release_variables: Variables de la release DAI
        configuration_api: API de configuration DAI
        
    Returns:
        dict: Variables mises à jour
    """
    # Récupérer le serveur GitLab configuré dans DAI
    gitlab_servers = configuration_api.searchByTypeAndTitle(
        "gitlab.Server", "GitLab Server"
    )
    if not gitlab_servers:
        raise GitLabError("Serveur GitLab 'GitLab Server' non configuré dans DAI")
    
    client = GitLabClient.from_dai_server(gitlab_servers[0])
    project_id = release_variables.get('gitlabProjectId', 'devops/gitops-repo')
    
    raw_content, components = read_components(
        gitlab_client=client,
        project_id=project_id
    )
    
    return {
        'componentsYaml': raw_content,
        'componentsList': [c['name'] for c in components]
    }