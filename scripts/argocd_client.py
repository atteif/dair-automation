import requests

class ArgoCDClient:
    def __init__(self, server, token):
        self.server = server
        self.headers = {"Authorization": f"Bearer {token}"}

    def sync_app(self, app):
        url = f"{self.server}/api/v1/applications/{app}/sync"
        return requests.post(url, headers=self.headers, json={})

    def get_app(self, app):
        url = f"{self.server}/api/v1/applications/{app}"
        return requests.get(url, headers=self.headers).json()