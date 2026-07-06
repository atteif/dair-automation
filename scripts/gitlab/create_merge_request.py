"""
Tâche: Créer une Merge Request dans GitLab.
"""

from ..common import Logger
from ..common.exceptions import GitLabError


def create_merge_request(gitlab_client, project_id, source_branch,
                         target_branch, component_name, image_tag,
                         target_environments, release_id):
    """
    Crée une Merge Request pour les changements GitOps.
    
    Args:
        gitlab_client: Client GitLab
        project_id (str): ID du projet
        source_branch (str): Branche source (release/...)
        target_branch (str): Branche cible (main)
        component_name (str): Nom du composant
        image_tag (str): Tag de l'image
        target_environments (list[str]): Environnements ciblés
        release_id (str): ID de la release
        
    Returns:
        dict: {'mr_iid': int, 'mr_url': str}
    """
    logger = Logger("create_merge_request")
    
    envs_str = ", ".join(target_environments)
    
    title = "deploy: {} v{} -> [{}]".format(
        component_name, image_tag, envs_str
    )
    
    description = """## Déploiement Automatique GitOps

| Propriété | Valeur |
|-----------|--------|
| **Composant** | `{component}` |
| **Version** | `{tag}` |
| **Environnements** | {envs} |
| **Release ID** | `{release_id}` |

### Changements
- Mise à jour du tag d'image vers `{tag}` dans les fichiers values

### Généré par
Digital.ai Release - Pipeline GitOps Automatisé

---
*⚠️ Cette MR a été générée automatiquement. Ne pas modifier manuellement.*
""".format(
        component=component_name,
        tag=image_tag,
        envs=envs_str,
        release_id=release_id
    )
    
    logger.info("Création de la Merge Request...")
    logger.info("  Source: {}", source_branch)
    logger.info("  Target: {}", target_branch)
    logger.info("  Titre: {}", title)
    
    try:
        mr_response = gitlab_client.create_merge_request(
            project=project_id,
            source_branch=source_branch,
            target_branch=target_branch,
            title=title,
            description=description,
            remove_source_branch=True,
            squash=True,
            labels=['auto-deploy', 'gitops', component_name]
        )
        
        mr_iid = mr_response.get('iid')
        mr_url = mr_response.get('web_url', '')
        
        logger.success("Merge Request créée: !{}", mr_iid)
        logger.info("  URL: {}", mr_url)
        
        return {
            'mr_iid': mr_iid,
            'mr_url': mr_url
        }
        
    except GitLabError as e:
        logger.error("Erreur création MR: {}", str(e))
        raise


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    from .client import GitLabClient
    
    gitlab_servers = configuration_api.searchByTypeAndTitle(
        "gitlab.Server", "GitLab Server"
    )
    client = GitLabClient.from_dai_server(gitlab_servers[0])
    
    result = create_merge_request(
        gitlab_client=client,
        project_id=release_variables['gitlabProjectId'],
        source_branch=release_variables['releaseBranch'],
        target_branch='main',
        component_name=release_variables['componentName'],
        image_tag=release_variables['imageTag'],
        target_environments=release_variables['targetEnvironments'],
        release_id=str(release_variables.get('releaseId', 'unknown'))
    )
    
    return {
        'mergeRequestIid': result['mr_iid'],
        'mergeRequestUrl': result['mr_url']
    }