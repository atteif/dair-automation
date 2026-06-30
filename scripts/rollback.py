def rollback(argocd, app):
    return argocd.sync_app(app)