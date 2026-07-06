"""
Client ArgoCD API réutilisable.
"""

import json

try:
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
except ImportError:
    from urllib2 import Request, urlopen, HTTPError

from ..common.exceptions import ArgoCDError


class ArgoCDClient:
    """Client pour l'API ArgoCD."""

    def __init__(self, base_url, auth_token, ssl_verify=False):
        """
        Args:
            base_url (str): URL d'ArgoCD (ex: https://argocd.company.com)
            auth_token (str): Token JWT ou API token
            ssl_verify (bool): Vérification SSL
        """
        self.base_url = base_url.rstrip('/')
        self.api_url = "{}/api/v1".format(self.base_url)
        self.auth_token = auth_token
        self.ssl_verify = ssl_verify

    @classmethod
    def from_dai_server(cls, server_config):
        """
        Crée un client depuis la configuration DAI Release.
        
        Args:
            server_config: Objet serveur ArgoCD configuré dans DAI
            
        Returns:
            ArgoCDClient
        """
        return cls(
            base_url=server_config.getProperty('url'),
            auth_token=server_config.getProperty('token')
        )

    def _get_ssl_context(self):
        """Retourne un contexte SSL."""
        import ssl
        if not self.ssl_verify:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            return ctx
        return None

    def _request(self, method, path, data=None, params=None):
        """
        Effectue une requête HTTP vers l'API ArgoCD.
        
        Args:
            method (str): HTTP method
            path (str): Chemin API (ex: /applications/myapp)
            data (dict): Corps JSON
            params (dict): Query parameters
            
        Returns:
            dict: Réponse JSON
            
        Raises:
            ArgoCDError: En cas d'erreur API
        """
        url = "{}{}".format(self.api_url, path)

        if params:
            try:
                from urllib.parse import urlencode
            except ImportError:
                from urllib import urlencode
            url += "?" + urlencode(params)

        payload = None
        if data is not None:
            payload = json.dumps(data).encode('utf-8')

        request = Request(url, data=payload)
        request.add_header('Authorization', 'Bearer {}'.format(self.auth_token))
        request.add_header('Content-Type', 'application/json')
        request.get_method = lambda: method

        try:
            ssl_ctx = self._get_ssl_context()
            if ssl_ctx:
                response = urlopen(request, context=ssl_ctx, timeout=30)
            else:
                response = urlopen(request, timeout=30)

            body = response.read().decode('utf-8')
            return json.loads(body) if body else {}

        except HTTPError as e:
            error_body = e.read().decode('utf-8')
            raise ArgoCDError(
                "ArgoCD API {} {} -> HTTP {}: {}".format(
                    method, path, e.code, error_body
                ),
                status_code=e.code
            )

    # --- Applications ---

    def get_application(self, app_name):
        """Récupère une application par nom."""
        return self._request('GET', '/applications/{}'.format(app_name))

    def application_exists(self, app_name):
        """Vérifie si une application existe."""
        try:
            self.get_application(app_name)
            return True
        except ArgoCDError as e:
            if e.status_code == 404:
                return False
            raise

    def create_application(self, app_spec):
        """Crée une nouvelle application."""
        return self._request('POST', '/applications', data=app_spec)

    def update_application(self, app_name, app_spec):
        """Met à jour une application existante."""
        return self._request(
            'PUT', '/applications/{}'.format(app_name), data=app_spec
        )

    def delete_application(self, app_name, cascade=True):
        """Supprime une application."""
        return self._request(
            'DELETE',
            '/applications/{}'.format(app_name),
            params={'cascade': str(cascade).lower()}
        )

    def sync_application(self, app_name, revision=None, prune=False,
                         dry_run=False, strategy='apply'):
        """
        Lance un sync sur une application.
        
        Args:
            app_name (str): Nom de l'application
            revision (str): Révision Git à sync
            prune (bool): Supprimer les ressources obsolètes
            dry_run (bool): Mode simulation
            strategy (str): 'apply' ou 'hook'
            
        Returns:
            dict: Résultat du sync
        """
        sync_request = {
            'prune': prune,
            'dryRun': dry_run,
            'strategy': {
                strategy: {'force': False}
            },
            'syncOptions': {
                'items': ['CreateNamespace=true']
            }
        }

        if revision:
            sync_request['revision'] = revision

        return self._request(
            'POST',
            '/applications/{}/sync'.format(app_name),
            data=sync_request
        )

    def get_application_status(self, app_name):
        """
        Récupère le statut détaillé d'une application.
        
        Returns:
            dict: {
                'sync_status': str,
                'health_status': str,
                'health_message': str,
                'operation_phase': str,
                'revision': str,
                'reconciled_at': str
            }
        """
        app = self.get_application(app_name)
        status = app.get('status', {})

        return {
            'sync_status': status.get('sync', {}).get('status', 'Unknown'),
            'health_status': status.get('health', {}).get('status', 'Unknown'),
            'health_message': status.get('health', {}).get('message', ''),
            'operation_phase': status.get('operationState', {}).get(
                'phase', 'Unknown'
            ),
            'revision': status.get('sync', {}).get('revision', ''),
            'reconciled_at': status.get('reconciledAt', ''),
            'resources': self._extract_resource_status(status)
        }

    def _extract_resource_status(self, status):
        """Extrait le statut des ressources individuelles."""
        resources = []
        for res in status.get('resources', []):
            resources.append({
                'kind': res.get('kind', ''),
                'name': res.get('name', ''),
                'namespace': res.get('namespace', ''),
                'status': res.get('status', ''),
                'health': res.get('health', {}).get('status', ''),
                'message': res.get('health', {}).get('message', '')
            })
        return resources

    def get_application_history(self, app_name):
        """Récupère l'historique de déploiement."""
        app = self.get_application(app_name)
        return app.get('status', {}).get('history', [])

    def list_applications(self, project=None, labels=None):
        """
        Liste les applications avec filtres optionnels.
        
        Args:
            project (str): Filtrer par projet ArgoCD
            labels (dict): Filtrer par labels
            
        Returns:
            list[dict]: Liste des applications
        """
        params = {}
        if project:
            params['project'] = project

        if labels:
            selector_parts = []
            for key, value in labels.items():
                selector_parts.append("{}={}".format(key, value))
            params['selector'] = ','.join(selector_parts)

        response = self._request('GET', '/applications', params=params)
        return response.get('items', [])