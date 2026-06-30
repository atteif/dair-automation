import requests

class GitLabClient:
    def __init__(self, token, project):
        self.token = token
        self.project = project

    def get_commit(self, repo, branch):
        url = f"https://gitlab.com/api/v4/projects/{self.project}/repository/commits/{branch}"
        headers = {"PRIVATE-TOKEN": self.token}
        return requests.get(url, headers=headers).json()