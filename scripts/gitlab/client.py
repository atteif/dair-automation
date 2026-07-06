"""
Client GitLab API réutilisable.
Compatible avec le contexte Digital.ai Release (Jython) et standalone.
"""

import json
import base64

try:
    # Python 3
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
    from urllib.parse import quote
except ImportError:
    # Python 2 / Jython
    from urllib2 import Request, urlopen, HTTPError
    from urllib import quote


class GitLabClient:
    """Client pour l'API GitLab v4."""

    def __init__(self, base_url, private_token, ssl_verify=True):
        """
        Args:
            base_url (str): URL de base GitLab (ex: https://gitlab.company.com)
            private_token (str): Token d'API GitLab
            ssl_verify (bool): Vérification SSL
        """
        self.base_url = base_url.rstrip('/')
        self.api_url = "{}/api/v4".format(self.base_url)
        self.private_token = private_token
        self.ssl_verify = ssl_verify

    @classmethod
    def from_dai_server(cls, server_config):
        """
        Crée un client depuis la configuration DAI Release.
        
        Args:
            server_config: Objet serveur GitLab configuré dans DAI
            
        Returns:
            GitLabClient
        """
        return cls(
            base_url=server_config.getProperty('url'),
            private_token=server_config.getProperty('token')
        )

    def _get_ssl_context(self):
        """Retourne un contexte SSL approprié."""
        import ssl
        if not self.ssl_verify:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            return ctx
        return None

    def _request(self, method, endpoint, data=None, params=None):
        """
        Effectue une requête HTTP vers l'API GitLab.
        
        Args:
            method (str): GET, POST, PUT, DELETE
            endpoint (str): Chemin API (ex: /projects/123/repository/files)
            data (dict): Corps de la requête
            params (dict): Paramètres de query string
            
        Returns:
            dict: Réponse JSON
        """
        url = "{}{}".format(self.api_url, endpoint)

        if params:
            query_parts = []
            for key, value in params.items():
                query_parts.append("{}={}".format(
                    quote(str(key)), quote(str(value))
                ))
            url += "?" + "&".join(query_parts)

        payload = None
        if data:
            payload = json.dumps(data).encode('utf-8')

        request = Request(url, data=payload)
        request.add_header('PRIVATE-TOKEN', self.private_token)
        request.add_header('Content-Type', 'application/json')
        request.get_method = lambda: method

        try:
            ssl_ctx = self._get_ssl_context()
            if ssl_ctx:
                response = urlopen(request, context=ssl_ctx, timeout=30)
            else:
                response = urlopen(request, timeout=30)

            response_body = response.read().decode('utf-8')
            if response_body:
                return json.loads(response_body)
            return {}

        except HTTPError as e:
            error_body = e.read().decode('utf-8')
            from ..common.exceptions import GitLabError
            raise GitLabError(
                "GitLab API {} {} -> HTTP {}: {}".format(
                    method, endpoint, e.code, error_body
                ),
                status_code=e.code
            )

    def _encode_project(self, project_path):
        """Encode le chemin du projet pour l'URL."""
        return quote(project_path, safe='')

    def get_file_content(self, project, file_path, branch="main"):
        """
        Récupère le contenu d'un fichier depuis GitLab.
        
        Args:
            project (str): ID ou chemin du projet
            file_path (str): Chemin du fichier dans le repo
            branch (str): Branche
            
        Returns:
            str: Contenu décodé du fichier
        """
        encoded_project = self._encode_project(project)
        encoded_file = quote(file_path, safe='')
        
        endpoint = "/projects/{}/repository/files/{}".format(
            encoded_project, encoded_file
        )
        
        response = self._request('GET', endpoint, params={'ref': branch})
        
        content = response.get('content', '')
        encoding = response.get('encoding', 'base64')
        
        if encoding == 'base64':
            return base64.b64decode(content).decode('utf-8')
        return content

    def update_file(self, project, file_path, content, branch, 
                    commit_message):
        """
        Met à jour un fichier dans GitLab.
        
        Args:
            project (str): ID ou chemin du projet
            file_path (str): Chemin du fichier
            content (str): Nouveau contenu
            branch (str): Branche cible
            commit_message (str): Message de commit
            
        Returns:
            dict: Réponse API
        """
        encoded_project = self._encode_project(project)
        encoded_file = quote(file_path, safe='')
        
        endpoint = "/projects/{}/repository/files/{}".format(
            encoded_project, encoded_file
        )
        
        return self._request('PUT', endpoint, data={
            'branch': branch,
            'content': content,
            'commit_message': commit_message,
            'encoding': 'text'
        })

    def create_file(self, project, file_path, content, branch, 
                    commit_message):
        """Crée un nouveau fichier dans GitLab."""
        encoded_project = self._encode_project(project)
        encoded_file = quote(file_path, safe='')
        
        endpoint = "/projects/{}/repository/files/{}".format(
            encoded_project, encoded_file
        )
        
        return self._request('POST', endpoint, data={
            'branch': branch,
            'content': content,
            'commit_message': commit_message,
            'encoding': 'text'
        })

    def create_branch(self, project, branch_name, source_branch="main"):
        """
        Crée une nouvelle branche.
        
        Args:
            project (str): ID ou chemin du projet
            branch_name (str): Nom de la nouvelle branche
            source_branch (str): Branche source
            
        Returns:
            dict: Réponse API
        """
        encoded_project = self._encode_project(project)
        endpoint = "/projects/{}/repository/branches".format(encoded_project)
        
        return self._request('POST', endpoint, data={
            'branch': branch_name,
            'ref': source_branch
        })

    def create_merge_request(self, project, source_branch, target_branch,
                             title, description="", 
                             remove_source_branch=True, squash=True,
                             labels=None):
        """
        Crée une Merge Request.
        
        Returns:
            dict: MR créée (contient 'iid')
        """
        encoded_project = self._encode_project(project)
        endpoint = "/projects/{}/merge_requests".format(encoded_project)
        
        data = {
            'source_branch': source_branch,
            'target_branch': target_branch,
            'title': title,
            'description': description,
            'remove_source_branch': remove_source_branch,
            'squash': squash
        }
        
        if labels:
            data['labels'] = ','.join(labels)
        
        return self._request('POST', endpoint, data=data)

    def merge_merge_request(self, project, mr_iid, squash=True,
                            merge_commit_message=None):
        """
        Merge une Merge Request.
        
        Args:
            project (str): ID ou chemin du projet
            mr_iid (int): IID de la MR
            squash (bool): Squash les commits
            
        Returns:
            dict: Réponse API
        """
        encoded_project = self._encode_project(project)
        endpoint = "/projects/{}/merge_requests/{}/merge".format(
            encoded_project, mr_iid
        )
        
        data = {'squash': squash}
        if merge_commit_message:
            data['merge_commit_message'] = merge_commit_message
        
        return self._request('PUT', endpoint, data=data)

    def create_tag(self, project, tag_name, ref, message=""):
        """
        Crée un tag Git.
        
        Args:
            project (str): ID ou chemin du projet
            tag_name (str): Nom du tag
            ref (str): Référence (branche, commit)
            message (str): Message du tag
            
        Returns:
            dict: Réponse API
        """
        encoded_project = self._encode_project(project)
        endpoint = "/projects/{}/repository/tags".format(encoded_project)
        
        return self._request('POST', endpoint, data={
            'tag_name': tag_name,
            'ref': ref,
            'message': message
        })