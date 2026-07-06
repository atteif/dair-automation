"""
Tâche: Construire la matrice de déploiement.
"""

import json
from ..common import Logger, YamlParser


def build_deployment_matrix(components_yaml, environments_yaml,
                            component_name, target_environments,
                            image_tag):
    """
    Construit la matrice complète de déploiement.
    
    Args:
        components_yaml (str): Contenu de components.yaml
        environments_yaml (str): Contenu de environments.yaml
        component_name (str): Composant sélectionné
        target_environments (list[str]): Environnements cibles
        image_tag (str): Tag d'image
        
    Returns:
        list[dict]: Matrice de déploiement ordonnée
    """
    logger = Logger("build_matrix")
    logger.section("Construction de la Matrice de Déploiement")
    
    components = YamlParser.extract_components(components_yaml)
    environments = YamlParser.extract_environments(environments_yaml)
    
    component = YamlParser.find_by_name(
        components, component_name, "Composant"
    )
    
    # Ordre de déploiement
    env_order = {
        'dev': 1, 'development': 1,
        'staging': 2, 'uat': 2, 'preprod': 2,
        'prod': 3, 'production': 3,
        'dr': 4, 'disaster-recovery': 4
    }
    
    matrix = []
    
    for env_config in environments:
        env_name = env_config['name']
        if env_name not in target_environments:
            continue
        
        app_name = "{}-{}".format(component_name, env_name)
        namespace = "{}-{}".format(
            env_config['namespace_prefix'], component_name
        )
        
        entry = {
            'order': env_order.get(env_name, 99),
            'app_name': app_name,
            'component_name': component_name,
            'component_display_name': component.get(
                'displayName', component_name
            ),
            'environment': env_name,
            'environment_display_name': env_config.get(
                'displayName', env_name
            ),
            'namespace': namespace,
            'cluster': env_config['k8sCluster'],
            'cluster_name': env_config.get('k8sClusterName', ''),
            'project': env_config.get('project', 'default'),
            'argocd_server': env_config['argocdServer'],
            'auto_sync': env_config.get('autoSync', False),
            'self_heal': env_config.get('selfHeal', False),
            'prune': env_config.get('prune', False),
            'approval_required': env_config.get('approvalRequired', False),
            'notification_channel': env_config.get(
                'notificationChannel', ''
            ),
            'image_tag': image_tag,
            'chart_path': component.get('chartPath', ''),
            'git_repo': component.get('gitRepoUrl', ''),
            'git_branch': component.get('gitBranch', 'main'),
            'helm_repo': component.get('helmRepo', ''),
            'helm_chart': component.get('helmChart', ''),
            'health_check_path': component.get('healthCheckPath', '')
        }
        
        matrix.append(entry)
    
    # Trier par ordre de déploiement
    matrix.sort(key=lambda x: x['order'])
    
    # Afficher la matrice
    logger.info("{} déploiement(s) planifié(s):", len(matrix))
    logger.table_header(
        "Ordre", "Application", "Environnement", "Cluster", "AutoSync",
        widths=[8, 25, 15, 35, 10]
    )
    
    for entry in matrix:
        logger.table_row(
            entry['order'],
            entry['app_name'],
            entry['environment'],
            entry['cluster'],
            str(entry['auto_sync']),
            widths=[8, 25, 15, 35, 10]
        )
    
    # Séparer les déploiements nécessitant une approbation
    needs_approval = [e for e in matrix if e['approval_required']]
    auto_deploy = [e for e in matrix if not e['approval_required']]
    
    if needs_approval:
        logger.warning(
            "Approbation requise pour: {}",
            [e['environment'] for e in needs_approval]
        )
    
    return matrix


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    matrix = build_deployment_matrix(
        components_yaml=release_variables['componentsYaml'],
        environments_yaml=release_variables['environmentsYaml'],
        component_name=release_variables['componentName'],
        target_environments=release_variables['targetEnvironments'],
        image_tag=release_variables['imageTag']
    )
    
    # Stocker les noms d'apps ArgoCD
    argocd_app_names = [e['app_name'] for e in matrix]
    
    # Déterminer si une approbation est nécessaire
    needs_approval = any(e['approval_required'] for e in matrix)
    approval_envs = [
        e['environment'] for e in matrix if e['approval_required']
    ]
    
    return {
        'deploymentMatrix': json.dumps(matrix),
        'argocdAppNames': argocd_app_names,
        'needsApproval': needs_approval,
        'approvalEnvs': approval_envs
    }