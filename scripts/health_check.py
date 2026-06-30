import time

def wait_healthy(argocd, app, timeout=300):
    start = time.time()
    while time.time() - start < timeout:
        data = argocd.get_app(app)
        if data.get("status", {}).get("health", {}).get("status") == "Healthy":
            return True
        time.sleep(5)
    return False