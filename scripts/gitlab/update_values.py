"""
Tâche: Mettre à jour les fichiers values-{env}.yaml dans GitLab.
"""

import datetime
from ..common import Logger, YamlParser
from ..common.exceptions import GitLabError


def update_values_files(gitlab_client, project_id, branch,
                        component_config, target_environments, 
                        image_tag, release_metadata=None):
    """
    Met à jour les fichiers values Helm pour chaque environnement cible.
    
    Args:
        gitlab_client: Client GitLab
        project_id (str): ID du projet
        branch (str): Branche de release
        component_config (dict): Configuration du composant
        target_environments (list[str]): Liste des noms d'environnements
        image_tag (str): Nouveau tag d'image
        release_metadata (dict): Métadonnées optionnelles
        
    Returns:
        dict: {env_name: 'updated' | 'created' | 'error: ...'}
    """
    logger = Logger("update_values")
    
    chart_path = component_config.get('chartPath', '')
    component_name = component_config.get('name', 'unknown')
    results = {}
    
    logger.section("Mise à jour des fichiers Values Helm")
    
    for env_name in target_environments:
        values_file = "{}/values-{}.yaml".format(chart_path, env_name)
        logger.info("Traitement: {}", values_file)
        
        # Lire le fichier values existant
        try:
            current_content = gitlab_client.get_file_content(
                project=project_id,
                file_path=values_file,
                branch=branch
            )
            values = YamlParser.parse(current_content)
            file_exists = True
            logger.info("  Fichier existant trouvé")
        except (GitLabError, ValueError):
            values = {}
            file_exists = False
            logger.warning("  Fichier non trouvé, sera créé")
        
        # Mettre à jour le tag de l'image
        if 'image' not in values:
            values['image'] = {}
        
        old_tag = values['image'].get('tag', 'N/A')
        values['image']['tag'] = image_tag
        
        # Ajouter les métadonnées de déploiement
        values['_deploymentMetadata'] = {
            'lastDeployedTag': image_tag,
            'previousTag': old_tag,
            'deployedAt': datetime.datetime.utcnow().isoformat() + 'Z',
            'deployedBy': (release_metadata or {}).get('owner', 'dai-release'),
            'releaseId': (release_metadata or {}).get('releaseId', 'N/A')
        }
        
        # Sérialiser
        updated_content = YamlParser.dump(values)
        
        commit_message = "chore({}): update image tag to {} for {} [dai-release]".format(
            component_name, image_tag, env_name
        )
        
        # Écrire dans GitLab
        try:
            if file_exists:
                gitlab_client.update_file(
                    project=project_id,
                    file_path=values_file,
                    content=updated_content,
                    branch=branch,
                    commit_message=commit_message
                )
                results[env_name] = 'updated'
            else:
                gitlab_client.create_file(
                    project=project_id,
                    file_path=values_file,
                    content=updated_content,
                    branch=branch,
                    commit_message=commit_message
                )
                results[env_name] = 'created'
            
            logger.success(
                "  {} -> tag: {} → {}",
                env_name, old_tag, image_tag
            )
            
        except GitLabError as e:
            logger.error("  Erreur pour {}: {}", env_name, str(e))
            results[env_name] = 'error: {}'.format(str(e))
    
    # Résumé
    logger.subsection("Résumé des mises à jour")
    for env_name, status in results.items():
        icon = "✅" if 'error' not in status else "❌"
        logger.info("  {} {} : {}", icon, env_name, status)
    
    return results


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    from .client import GitLabClient
    
    gitlab_servers = configuration_api.searchByTypeAndTitle(
        "gitlab.Server", "GitLab Server"
    )
    client = GitLabClient.from_dai_server(gitlab_servers[0])
    
    results = update_values_files(
        gitlab_client=client,
        project_id=release_variables['gitlabProjectId'],
        branch=release_variables['releaseBranch'],
        component_config=release_variables['componentConfig'],
        target_environments=release_variables['targetEnvironments'],
        image_tag=release_variables['imageTag'],
        release_metadata={
            'owner': release_variables.get('releaseOwner', 'unknown'),
            'releaseId': release_variables.get('releaseId', 'unknown')
        }
    )
    
    return {'valuesUpdateResults': results}