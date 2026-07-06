"""
Exceptions personnalisées pour le pipeline de déploiement.
"""


class DeploymentError(Exception):
    """Erreur générique de déploiement."""
    
    def __init__(self, message, environment=None, component=None):
        self.environment = environment
        self.component = component
        super(DeploymentError, self).__init__(message)


class ComponentNotFoundError(DeploymentError):
    """Composant introuvable dans le catalogue."""
    
    def __init__(self, component_name, available_components=None):
        self.available = available_components or []
        message = "Composant '{}' non trouvé. Disponibles: {}".format(
            component_name, self.available
        )
        super(ComponentNotFoundError, self).__init__(
            message, component=component_name
        )


class EnvironmentNotFoundError(DeploymentError):
    """Environnement introuvable dans le catalogue."""
    
    def __init__(self, env_name, available_envs=None):
        self.available = available_envs or []
        message = "Environnement '{}' non trouvé. Disponibles: {}".format(
            env_name, self.available
        )
        super(EnvironmentNotFoundError, self).__init__(
            message, environment=env_name
        )


class ArgoCDError(DeploymentError):
    """Erreur lors de l'interaction avec ArgoCD."""
    
    def __init__(self, message, app_name=None, status_code=None):
        self.app_name = app_name
        self.status_code = status_code
        super(ArgoCDError, self).__init__(message)


class GitLabError(DeploymentError):
    """Erreur lors de l'interaction avec GitLab."""
    
    def __init__(self, message, project=None, status_code=None):
        self.project = project
        self.status_code = status_code
        super(GitLabError, self).__init__(message)


class ValidationError(DeploymentError):
    """Erreur de validation de configuration."""
    pass


class TimeoutError(DeploymentError):
    """Timeout lors d'une opération."""
    
    def __init__(self, operation, timeout_seconds):
        message = "Timeout après {}s pour: {}".format(
            timeout_seconds, operation
        )
        super(TimeoutError, self).__init__(message)