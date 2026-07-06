"""
Tâche: Envoyer des notifications (Slack, Teams, etc.).
"""

import json

try:
    from urllib.request import Request, urlopen
except ImportError:
    from urllib2 import Request, urlopen

from ..common import Logger


def send_slack_notification(webhook_url, component_name, image_tag,
                            target_environments, overall_success,
                            release_id, report_text=""):
    """
    Envoie une notification Slack.
    
    Args:
        webhook_url (str): URL du webhook Slack
        component_name (str): Nom du composant
        image_tag (str): Tag déployé
        target_environments (list[str]): Environnements ciblés
        overall_success (bool): Succès global
        release_id (str): ID de la release
        report_text (str): Rapport en texte brut
        
    Returns:
        bool: True si envoyé avec succès
    """
    logger = Logger("notify_slack")
    
    if not webhook_url:
        logger.warning("Pas de webhook Slack configuré, skip")
        return False
    
    # Construire le message Slack
    status_emoji = "✅" if overall_success else "❌"
    status_text = "RÉUSSI" if overall_success else "ÉCHOUÉ"
    color = "#36a64f" if overall_success else "#ff0000"
    
    envs_str = ", ".join(target_environments)
    
    slack_payload = {
        "attachments": [
            {
                "color": color,
                "blocks": [
                    {
                        "type": "header",
                        "text": {
                            "type": "plain_text",
                            "text": "{} Déploiement {} - {} v{}".format(
                                status_emoji, status_text,
                                component_name, image_tag
                            )
                        }
                    },
                    {
                        "type": "section",
                        "fields": [
                            {
                                "type": "mrkdwn",
                                "text": "*Composant:*\n{}".format(
                                    component_name
                                )
                            },
                            {
                                "type": "mrkdwn",
                                "text": "*Version:*\n{}".format(image_tag)
                            },
                            {
                                "type": "mrkdwn",
                                "text": "*Environnements:*\n{}".format(
                                    envs_str
                                )
                            },
                            {
                                "type": "mrkdwn",
                                "text": "*Release:*\n{}".format(release_id)
                            }
                        ]
                    }
                ]
            }
        ]
    }
    
    if report_text and not overall_success:
        slack_payload["attachments"][0]["blocks"].append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "```{}```".format(report_text[:2900])
            }
        })
    
    try:
        payload_bytes = json.dumps(slack_payload).encode('utf-8')
        request = Request(webhook_url, data=payload_bytes)
        request.add_header('Content-Type', 'application/json')
        
        response = urlopen(request, timeout=10)
        logger.success("Notification Slack envoyée")
        return True
        
    except Exception as e:
        logger.error("Erreur envoi Slack: {}", str(e))
        return False


def run_in_dai(release_variables, configuration_api):
    """Point d'entrée DAI Release."""
    # Récupérer le webhook depuis la config DAI
    try:
        slack_configs = configuration_api.searchByTypeAndTitle(
            "slack.Server", "Slack Webhook"
        )
        webhook_url = slack_configs[0].getProperty('webhookUrl') if slack_configs else ''
    except Exception:
        webhook_url = release_variables.get('slackWebhookUrl', '')
    
    success = send_slack_notification(
        webhook_url=webhook_url,
        component_name=release_variables['componentName'],
        image_tag=release_variables['imageTag'],
        target_environments=release_variables['targetEnvironments'],
        overall_success=release_variables.get('overallSuccess', False),
        release_id=str(release_variables.get('releaseId', 'N/A')),
        report_text=release_variables.get('deploymentReport', '')
    )
    
    return {'notificationSent': success}