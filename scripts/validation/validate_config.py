"""
Tâche: Valider la configuration (composant + environnements sélectionnés).
"""

from ..common import Logger, YamlParser
from ..common.exceptions import (
    ComponentNotFoundError,
    EnvironmentNotFoundError,
    ValidationError
)


def validate_configuration(components_yaml, environments_yaml,
                           selected_component, selected_environments,
                           image_tag):
    """
    Valide la cohérence de la configuration de déploiement.
    
    Args:
        components_yaml (str): Contenu brut de components.yaml
        environments_yaml (str): Contenu brut de environments.yaml
        selected_component (str): Nom du composant sélectionné
        selected_environments (list[str]): Noms des envs sélectionnés
        image_tag (str): Tag de l'image
        
    Returns:
        dict: {
            'valid': bool,
            'component': dict,
            'environments': list[dict],
            'warnings': list[str],
            'errors': list[str]
        }
    """
    logger = Logger("validate_config")
    logger.section("Validation de la Configuration")
    
    warnings = []
    errors = []
    
    # --- Parse YAML ---
    try:
        components = YamlParser.extract_components(components_yaml)
    except ValueError as e:
        errors.append("Erreur components.yaml: {}".format(str(e)))
        return {'valid': False, 'errors': errors, 'warnings': warnings}
    
    try:
        environments = YamlParser.extract_environments(environments_yaml)
    except ValueError as e:
        errors.append("Erreur environments.yaml: {}".format(str(e)))
        return {'valid': False, 'errors': errors, 'warnings': warnings}
    
    # --- Valider le composant ---
    component = None
    try:
        component = YamlParser.find_by_name(
            components, selected_component, "Composant"
        )
        logger.success("Composant trouvé: {} ({})",
                       component.get('displayName', selected_component),
                       selected_component)
    except ValueError as e:
        errors.append(str(e))
    
    # --- Valider les environnements ---
    valid_envs = []
    all_env_names = [e['name'] for e in environments]
    
    for env_name in selected_environments:
        try:
            env = YamlParser.find_by_name(
                environments, env_name, "Environnement"
            )
            valid_envs.append(env)
            logger.success("Environnement trouvé: {} ({})",
                          env.get('displayName', env_name), env_name)
        except ValueError:
            errors.append(
                "Environnement '{}' non trouvé. Disponibles: {}".format(
                    env_name, all_env_names
                )
            )
    
    # --- Valider le tag d'image ---
    if not image_tag or not image_tag.strip():
        errors.append("Le tag d'image est vide")
    elif image_tag == 'latest':
        warnings.append(
            "Utilisation du tag 'latest' - non recommandé pour prod"
        )
    
    # --- Vérifier les dépendances ---
    if component:
        dependencies = component.get('dependencies', [])
        if dependencies:
            logger.warning(
                "Dépendances détectées: {}", dependencies
            )
            warnings.append(
                "Le composant a des dépendances: {}. "
                "Assurez-vous qu'elles sont déployées.".format(dependencies)
            )
    
    # --- Vérifier prod/dr avec tag latest ---
    prod_envs = {'prod', 'dr', 'production'}
    selected_prod = set(selected_environments) & prod_envs
    if selected_prod and image_tag == 'latest':
        errors.append(
            "Interdit de déployer le tag 'latest' sur: {}".format(
                list(selected_prod)
            )
        )
    
    # --- Vérifier que le chart existe ---
    if component:
        chart_path = component.get('chartPath', '')
        if not chart_path:
            errors.append("chartPath non défini pour le composant")
        
        git_repo = component.get('gitRepoUrl', '')
        if not git_repo:
            errors.append("gitRepoUrl non défini pour le composant")
    
    # --- Résultat ---
    is_valid = len(errors) == 0
    
    if warnings:
        logger.subsection("Avertissements")
        for w in warnings:
            logger.warning("  {}", w)
    
    if errors:
        logger.subsection("Erreurs")
        for e in errors:
            logger.error("  {}", e)
    
    if is_valid:
        logger.success("Configuration VALIDE")
    else:
        logger.error("Configuration INVALIDE - {} erreur(s)", len(errors))
    
    return {
        'valid': is_valid,
        'component': component,
        'environments': valid_envs,
        'warnings': warnings,
        'errors': errors
    }


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    result = validate_configuration(
        components_yaml=release_variables['componentsYaml'],
        environments_yaml=release_variables['environmentsYaml'],
        selected_component=release_variables['componentName'],
        selected_environments=release_variables['targetEnvironments'],
        image_tag=release_variables['imageTag']
    )
    
    if not result['valid']:
        raise ValidationError(
            "Validation échouée: {}".format(result['errors'])
        )
    
    # Convertir le component config en map string pour DAI
    comp = result['component']
    component_config = {}
    for key, value in comp.items():
        component_config[str(key)] = str(value) if not isinstance(value, (list, dict)) else json.dumps(value)
    
    return {
        'componentConfig': component_config,
        'validationWarnings': result['warnings']
    }