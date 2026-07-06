"""
Tâche: Construire la spécification d'une Application ArgoCD.
"""

from ..common import Logger


def build_application_spec(component_config, env_config, image_tag,
                           release_id, owner="dai-release"):
    """
    Construit le manifeste YAML d'une Application ArgoCD.
    
    Args:
        component_config (dict): Configuration du composant
        env_config (dict): Configuration de l'environnement
        image_tag (str): Tag de l'image Docker
        release_id (str): ID de la release DAI
        owner (str): Propriétaire du déploiement
        
    Returns:
        dict: Spécification ArgoCD Application
    """
    logger = Logger("build_app_spec")
    
    component_name = component_config['name']
    env_name = env_config['name']
    app_name = "{}-{}".format(component_name, env_name)
    namespace = "{}-{}".format(env_config['namespace_prefix'], component_name)
    
    logger.info("Construction du spec ArgoCD pour: {}", app_name)
    
    # --- Métadonnées ---
    metadata = {
        'name': app_name,
        'namespace': 'argocd',
        'labels': {
            'app.kubernetes.io/managed-by': 'digitalai-release',
            'app.kubernetes.io/component': component_name,
            'app.kubernetes.io/environment': env_name,
            'app.kubernetes.io/version': image_tag,
            'dai-release/release-id': str(release_id)
        },
        'annotations': {
            'dai-release/deployed-by': owner,
            'dai-release/component-display-name': component_config.get(
                'displayName', component_name
            )
        },
        'finalizers': ['resources-finalizer.argocd.argoproj.io']
    }
    
    # Ajouter les annotations de notification si configurées
    notification_channel = env_config.get('notificationChannel', '')
    if notification_channel:
        metadata['annotations'].update({
            'notifications.argoproj.io/subscribe.on-sync-succeeded.slack':
                notification_channel,
            'notifications.argoproj.io/subscribe.on-sync-failed.slack':
                notification_channel,
            'notifications.argoproj.io/subscribe.on-health-degraded.slack':
                notification_channel
        })
    
    # --- Source ---
    source = _build_source(component_config, env_name, image_tag)
    
    # --- Destination ---
    destination = {
        'server': env_config['k8sCluster'],
        'namespace': namespace
    }
    
    # --- Sync Policy ---
    sync_policy = _build_sync_policy(env_config)
    
    # --- Assemblage final ---
    app_spec = {
        'apiVersion': 'argoproj.io/v1alpha1',
        'kind': 'Application',
        'metadata': metadata,
        'spec': {
            'project': env_config.get('project', 'default'),
            'source': source,
            'destination': destination,
            'syncPolicy': sync_policy
        }
    }
    
    logger.success("Spec ArgoCD construite pour {}", app_name)
    logger.info("  Namespace: {}", namespace)
    logger.info("  Cluster: {}", env_config['k8sCluster'])
    logger.info("  AutoSync: {}", env_config.get('autoSync', False))
    
    return app_spec


def _build_source(component_config, env_name, image_tag):
    """
    Construit la section 'source' du spec ArgoCD.
    Supporte: chart local dans le repo OU chart depuis un Helm repo.
    
    Args:
        component_config (dict): Config du composant
        env_name (str): Nom de l'environnement
        image_tag (str): Tag de l'image
        
    Returns:
        dict: Section source
    """
    helm_repo = component_config.get('helmRepo', '')
    chart_path = component_config.get('chartPath', '')
    git_repo = component_config.get('gitRepoUrl', '')
    git_branch = component_config.get('gitBranch', 'main')
    
    helm_params = [
        {'name': 'image.tag', 'value': image_tag}
    ]
    
    if helm_repo:
        # Chart depuis un Helm repository externe
        source = {
            'repoURL': helm_repo,
            'chart': component_config.get('helmChart', ''),
            'targetRevision': component_config.get('helmVersion', '*'),
            'helm': {
                'parameters': helm_params,
                'valueFiles': []  # Pas de values locaux pour un chart distant
            }
        }
        
        # Si on a aussi un repo git pour les values
        if git_repo and chart_path:
            # Utiliser les values depuis le git repo (ArgoCD multi-source)
            source['helm']['valueFiles'] = [
                '$values/values.yaml',
                '$values/values-{}.yaml'.format(env_name)
            ]
    else:
        # Chart local dans le repo Git
        source = {
            'repoURL': git_repo,
            'targetRevision': git_branch,
            'path': chart_path,
            'helm': {
                'valueFiles': [
                    'values.yaml',
                    'values-{}.yaml'.format(env_name)
                ],
                'parameters': helm_params
            }
        }
    
    return source


def _build_sync_policy(env_config):
    """
    Construit la sync policy selon la configuration de l'environnement.
    
    Args:
        env_config (dict): Configuration de l'environnement
        
    Returns:
        dict: Sync policy
    """
    sync_options = [
        'CreateNamespace=true',
        'PruneLast=true',
        'ApplyOutOfSyncOnly=true',
        'ServerSideApply=false'
    ]
    
    sync_policy = {
        'syncOptions': sync_options
    }
    
    if env_config.get('autoSync', False):
        sync_policy['automated'] = {
            'selfHeal': env_config.get('selfHeal', False),
            'prune': env_config.get('prune', False),
            'allowEmpty': False
        }
        sync_policy['retry'] = {
            'limit': 3,
            'backoff': {
                'duration': '30s',
                'factor': 2,
                'maxDuration': '5m'
            }
        }
    
    return sync_policy


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    from ..common import YamlParser
    
    components = YamlParser.extract_components(
        release_variables['componentsYaml']
    )
    environments = YamlParser.extract_environments(
        release_variables['environmentsYaml']
    )
    
    component = YamlParser.find_by_name(
        components, release_variables['componentName'], "Composant"
    )
    
    app_specs = {}
    for env_name in release_variables['targetEnvironments']:
        env = YamlParser.find_by_name(environments, env_name, "Environnement")
        
        spec = build_application_spec(
            component_config=component,
            env_config=env,
            image_tag=release_variables['imageTag'],
            release_id=str(release_variables.get('releaseId', 'unknown')),
            owner=release_variables.get('releaseOwner', 'dai-release')
        )
        app_specs[env_name] = spec
    
    return {'argocdAppSpecs': app_specs}