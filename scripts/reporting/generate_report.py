"""
Tâche: Générer le rapport de déploiement final.
"""

import json
import datetime
from ..common import Logger


def generate_deployment_report(component_name, component_config,
                                image_tag, target_environments,
                                deployment_results, wait_results,
                                health_results, release_metadata):
    """
    Génère un rapport de déploiement détaillé.
    
    Args:
        component_name (str): Nom du composant
        component_config (dict): Config du composant
        image_tag (str): Tag déployé
        target_environments (list[str]): Environnements ciblés
        deployment_results (dict): Résultats de création ArgoCD
        wait_results (dict): Résultats d'attente sync
        health_results (dict): Résultats des health checks
        release_metadata (dict): Métadonnées de la release
        
    Returns:
        dict: {
            'report_text': str,
            'report_json': dict,
            'overall_success': bool
        }
    """
    logger = Logger("generate_report")
    
    report_lines = []
    overall_success = True
    env_summaries = []
    
    # --- En-tête ---
    report_lines.append("=" * 70)
    report_lines.append("📋 RAPPORT DE DÉPLOIEMENT")
    report_lines.append("=" * 70)
    report_lines.append("")
    report_lines.append("📦 Composant    : {} ({})".format(
        component_config.get('displayName', component_name),
        component_name
    ))
    report_lines.append("🏷️  Version      : {}".format(image_tag))
    report_lines.append("👤 Déployé par  : {}".format(
        release_metadata.get('owner', 'N/A')
    ))
    report_lines.append("🕐 Release ID   : {}".format(
        release_metadata.get('releaseId', 'N/A')
    ))
    report_lines.append("📅 Date         : {}".format(
        datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    ))
    report_lines.append("")
    
    # --- Tableau des résultats ---
    report_lines.append("-" * 70)
    report_lines.append(
        "{:<15} {:<3} {:<12} {:<12} {:<10} {:<15}".format(
            "Environnement", "", "ArgoCD", "Sync", "Health", "App Name"
        )
    )
    report_lines.append("-" * 70)
    
    for env_name in target_environments:
        # Résultat création ArgoCD
        deploy_res = deployment_results.get(env_name, {})
        deploy_action = deploy_res.get('action', 'unknown')
        
        # Résultat sync
        wait_res = wait_results.get(env_name, {})
        sync_success = wait_res.get('success', False)
        sync_elapsed = wait_res.get('elapsed_seconds', 'N/A')
        
        # Résultat health check
        health_res = health_results.get(env_name, {})
        health_ok = health_res.get('healthy', False)
        health_skipped = health_res.get('skipped', False)
        
        # Déterminer le statut global pour cet env
        if deploy_action == 'error':
            env_status = "❌ ERREUR"
            overall_success = False
        elif deploy_action == 'dry_run':
            env_status = "🔍 DRY RUN"
        elif not sync_success and deploy_action != 'dry_run':
            env_status = "⚠️  SYNC_FAIL"
            overall_success = False
        elif not health_ok and not health_skipped:
            env_status = "⚠️  UNHEALTHY"
            overall_success = False
        else:
            env_status = "✅ OK"
        
        app_name = "{}-{}".format(component_name, env_name)
        
        # ArgoCD status
        argocd_str = deploy_action
        
        # Sync status
        if sync_success:
            sync_str = "{}s".format(sync_elapsed)
        elif deploy_action == 'dry_run':
            sync_str = "N/A"
        else:
            sync_str = wait_res.get('error', 'failed')[:10]
        
        # Health status
        if health_skipped:
            health_str = "skipped"
        elif health_ok:
            health_str = "healthy"
        else:
            health_str = "unhealthy"
        
        icon = "✅" if "OK" in env_status or "DRY" in env_status else "❌"
        
        report_lines.append(
            "{:<15} {:<3} {:<12} {:<12} {:<10} {:<15}".format(
                env_name, icon, argocd_str, sync_str, health_str, app_name
            )
        )
        
        env_summaries.append({
            'environment': env_name,
            'app_name': app_name,
            'status': env_status,
            'argocd_action': deploy_action,
            'sync_success': sync_success,
            'sync_elapsed': sync_elapsed,
            'health_ok': health_ok,
            'health_skipped': health_skipped
        })
    
    report_lines.append("-" * 70)
    report_lines.append("")
    
    # --- Résultat global ---
    if overall_success:
        report_lines.append("🎉 DÉPLOIEMENT RÉUSSI!")
    else:
        report_lines.append(
            "⚠️  DÉPLOIEMENT AVEC DES PROBLÈMES - Action requise!"
        )
    
    report_lines.append("")
    
    # --- Liens ArgoCD ---
    report_lines.append("🔗 Liens ArgoCD:")
    for env_name in target_environments:
        app_name = "{}-{}".format(component_name, env_name)
        report_lines.append(
            "  {} → https://argocd-{}.company.com/applications/{}".format(
                env_name, env_name, app_name
            )
        )
    
    report_text = "\n".join(report_lines)
    
    # Afficher le rapport
    print(report_text)
    
    # Construire le rapport JSON
    report_json = {
        'component': component_name,
        'version': image_tag,
        'timestamp': datetime.datetime.utcnow().isoformat() + 'Z',
        'release_id': release_metadata.get('releaseId', 'N/A'),
        'deployed_by': release_metadata.get('owner', 'N/A'),
        'overall_success': overall_success,
        'environments': env_summaries
    }
    
    return {
        'report_text': report_text,
        'report_json': report_json,
        'overall_success': overall_success
    }


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    result = generate_deployment_report(
        component_name=release_variables['componentName'],
        component_config=release_variables.get('componentConfig', {}),
        image_tag=release_variables['imageTag'],
        target_environments=release_variables['targetEnvironments'],
        deployment_results=release_variables.get('argocdCreateResults', {}),
        wait_results=release_variables.get('waitResults', {}),
        health_results=release_variables.get('healthCheckResults', {}),
        release_metadata={
            'releaseId': release_variables.get('releaseId', 'N/A'),
            'owner': release_variables.get('releaseOwner', 'N/A')
        }
    )
    
    return {
        'deploymentReport': result['report_text'],
        'deploymentReportJson': json.dumps(result['report_json']),
        'overallSuccess': result['overall_success']
    }