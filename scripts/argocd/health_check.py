"""
Tâche: Vérification de santé applicative (endpoints HTTP).
"""

import json

try:
    from urllib.request import urlopen, Request
    from urllib.error import URLError
except ImportError:
    from urllib2 import urlopen, Request, URLError

from ..common import Logger


def check_application_health(component_config, env_configs,
                              target_environments, timeout=10):
    """
    Vérifie la santé applicative via des endpoints HTTP.
    
    Args:
        component_config (dict): Config du composant (contient healthCheckPath)
        env_configs (list[dict]): Configs des environnements
        target_environments (list[str]): Noms des envs cibles
        timeout (int): Timeout HTTP en secondes
        
    Returns:
        dict: {env_name: {status_code, healthy, response_time_ms, error}}
    """
    logger = Logger("health_check")
    logger.section("Health Checks Applicatifs")
    
    health_path = component_config.get('healthCheckPath', '')
    component_name = component_config['name']
    
    if not health_path:
        logger.info("Pas de healthCheckPath configuré pour {}, skip",
                    component_name)
        return {env: {'healthy': True, 'skipped': True} 
                for env in target_environments}
    
    results = {}
    
    for env_config in env_configs:
        env_name = env_config['name']
        if env_name not in target_environments:
            continue
        
        # Construire l'URL (convention: {component}-{env}.company.com)
        health_url = "https://{}-{}.company.com{}".format(
            component_name, env_name, health_path
        )
        
        logger.info("🏥 {} -> {}", env_name, health_url)
        
        import time
        start_time = time.time()
        
        try:
            request = Request(health_url)
            request.add_header('User-Agent', 'DAI-Release-HealthCheck/1.0')
            
            # SSL context permissif pour les envs internes
            import ssl
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            
            response = urlopen(request, context=ctx, timeout=timeout)
            status_code = response.getcode()
            response_body = response.read().decode('utf-8')
            elapsed_ms = int((time.time() - start_time) * 1000)
            
            healthy = status_code == 200
            
            if healthy:
                logger.success(
                    "  {} - HTTP {} ({}ms)", env_name, status_code, elapsed_ms
                )
            else:
                logger.warning(
                    "  {} - HTTP {} ({}ms)", env_name, status_code, elapsed_ms
                )
            
            results[env_name] = {
                'healthy': healthy,
                'status_code': status_code,
                'response_time_ms': elapsed_ms,
                'body_preview': response_body[:200]
            }
            
        except URLError as e:
            elapsed_ms = int((time.time() - start_time) * 1000)
            logger.error("  {} - Erreur: {} ({}ms)", 
                        env_name, str(e), elapsed_ms)
            results[env_name] = {
                'healthy': False,
                'status_code': 0,
                'response_time_ms': elapsed_ms,
                'error': str(e)
            }
        except Exception as e:
            logger.error("  {} - Exception: {}", env_name, str(e))
            results[env_name] = {
                'healthy': False,
                'error': str(e)
            }
    
    return results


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
    
    results = check_application_health(
        component_config=component,
        env_configs=environments,
        target_environments=release_variables['targetEnvironments']
    )
    
    return {'healthCheckResults': results}