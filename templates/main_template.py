"""
Orchestrateur principal - Assemble tous les modules pour Digital.ai Release.

Ce fichier est le point d'entrée unique qui peut être utilisé soit:
1. Comme script monolithique dans une seule ScriptTask DAI
2. Comme référence pour créer les ScriptTasks individuelles
3. En mode standalone pour les tests

Usage dans DAI Release ScriptTask:
    execfile('/path/to/scripts/gitlab/read_components.py')
    ou
    import scripts.gitlab.read_components as task
    task.run_in_dai(releaseVariables, configurationApi)
"""

import json
import sys

# Ajouter le répertoire parent au path si nécessaire
# sys.path.insert(0, '/opt/dai-scripts')


class DeploymentOrchestrator:
    """
    Orchestre le pipeline complet de déploiement GitOps.
    Chaque méthode correspond à une ScriptTask dans DAI Release.
    """

    def __init__(self, release_variables, configuration_api=None,
                 release_api=None):
        """
        Args:
            release_variables (dict): Variables de la release DAI
            configuration_api: API de configuration DAI (None en standalone)
            release_api: API release DAI (None en standalone)
        """
        self.vars = release_variables
        self.config_api = configuration_api
        self.release_api = release_api
        self._results = {}

    def _update_vars(self, new_vars):
        """Met à jour les variables de release."""
        self.vars.update(new_vars)
        self._results.update(new_vars)

    # =========================================================
    # PHASE 1: INITIALISATION
    # =========================================================

    def step_01_read_components(self):
        """Étape 1.1: Lire components.yaml depuis GitLab."""
        from scripts.gitlab.read_components import read_components
        from scripts.gitlab.client import GitLabClient
        
        client = self._get_gitlab_client()
        raw, components = read_components(
            gitlab_client=client,
            project_id=self.vars['gitlabProjectId']
        )
        
        self._update_vars({
            'componentsYaml': raw,
            'componentsList': [c['name'] for c in components]
        })

    def step_02_read_environments(self):
        """Étape 1.2: Lire environments.yaml depuis GitLab."""
        from scripts.gitlab.read_environments import read_environments
        from scripts.gitlab.client import GitLabClient
        
        client = self._get_gitlab_client()
        raw, environments = read_environments(
            gitlab_client=client,
            project_id=self.vars['gitlabProjectId']
        )
        
        self._update_vars({
            'environmentsYaml': raw,
            'environmentsList': [e['name'] for e in environments]
        })

    def step_03_validate(self):
        """Étape 1.3: Valider la configuration."""
        from scripts.validation.validate_config import validate_configuration
        
        result = validate_configuration(
            components_yaml=self.vars['componentsYaml'],
            environments_yaml=self.vars['environmentsYaml'],
            selected_component=self.vars['componentName'],
            selected_environments=self.vars['targetEnvironments'],
            image_tag=self.vars['imageTag']
        )
        
        if not result['valid']:
            raise Exception(
                "Validation échouée: {}".format(result['errors'])
            )
        
        # Convertir la config du composant
        comp = result['component']
        config = {}
        for k, v in comp.items():
            config[str(k)] = (
                str(v) if not isinstance(v, (list, dict)) 
                else json.dumps(v)
            )
        
        self._update_vars({
            'componentConfig': config,
            'validationWarnings': result['warnings']
        })

    def step_04_build_matrix(self):
        """Étape 1.4: Construire la matrice de déploiement."""
        from scripts.validation.build_deployment_matrix import (
            build_deployment_matrix
        )
        
        matrix = build_deployment_matrix(
            components_yaml=self.vars['componentsYaml'],
            environments_yaml=self.vars['environmentsYaml'],
            component_name=self.vars['componentName'],
            target_environments=self.vars['targetEnvironments'],
            image_tag=self.vars['imageTag']
        )
        
        self._update_vars({
            'deploymentMatrix': json.dumps(matrix),
            'argocdAppNames': [e['app_name'] for e in matrix],
            'needsApproval': any(
                e['approval_required'] for e in matrix
            ),
            'approvalEnvs': [
                e['environment'] for e in matrix 
                if e['approval_required']
            ]
        })

    # =========================================================
    # PHASE 2: GITOPS (GitLab)
    # =========================================================

    def step_05_create_branch(self):
        """Étape 2.1: Créer la branche de release."""
        from scripts.gitlab.create_branch import create_release_branch
        
        client = self._get_gitlab_client()
        branch = create_release_branch(
            gitlab_client=client,
            project_id=self.vars['gitlabProjectId'],
            component_name=self.vars['componentName'],
            image_tag=self.vars['imageTag'],
            release_id=self.vars.get('releaseId', 'standalone')
        )
        
        self._update_vars({'releaseBranch': branch})

    def step_06_update_values(self):
        """Étape 2.2: Mettre à jour les values files."""
        from scripts.gitlab.update_values import update_values_files
        from scripts.common import YamlParser
        
        # Reconstruire la config du composant depuis la map
        comp_config = self.vars['componentConfig']
        if isinstance(comp_config, str):
            comp_config = json.loads(comp_config)
        
        client = self._get_gitlab_client()
        results = update_values_files(
            gitlab_client=client,
            project_id=self.vars['gitlabProjectId'],
            branch=self.vars['releaseBranch'],
            component_config=comp_config,
            target_environments=self.vars['targetEnvironments'],
            image_tag=self.vars['imageTag'],
            release_metadata={
                'owner': self.vars.get('releaseOwner', 'dai-release'),
                'releaseId': self.vars.get('releaseId', 'N/A')
            }
        )
        
        self._update_vars({'valuesUpdateResults': results})

    def step_07_create_mr(self):
        """Étape 2.3: Créer la Merge Request."""
        from scripts.gitlab.create_merge_request import (
            create_merge_request
        )
        
        client = self._get_gitlab_client()
        result = create_merge_request(
            gitlab_client=client,
            project_id=self.vars['gitlabProjectId'],
            source_branch=self.vars['releaseBranch'],
            target_branch='main',
            component_name=self.vars['componentName'],
            image_tag=self.vars['imageTag'],
            target_environments=self.vars['targetEnvironments'],
            release_id=self.vars.get('releaseId', 'standalone')
        )
        
        self._update_vars({
            'mergeRequestIid': result['mr_iid'],
            'mergeRequestUrl': result['mr_url']
        })

    def step_08_merge_mr(self):
        """Étape 2.4: Merger la MR."""
        from scripts.gitlab.merge_mr import merge_merge_request
        
        client = self._get_gitlab_client()
        merge_merge_request(
            gitlab_client=client,
            project_id=self.vars['gitlabProjectId'],
            mr_iid=self.vars['mergeRequestIid'],
            release_id=self.vars.get('releaseId', 'standalone')
        )

    # =========================================================
    # PHASE 3: DÉPLOIEMENT ARGOCD
    # =========================================================

    def step_09_build_argocd_specs(self):
        """Étape 3.1: Construire les specs ArgoCD."""
        from scripts.argocd.build_app_spec import build_application_spec
        from scripts.common import YamlParser
        
        components = YamlParser.extract_components(
            self.vars['componentsYaml']
        )
        environments = YamlParser.extract_environments(
            self.vars['environmentsYaml']
        )
        
        component = YamlParser.find_by_name(
            components, self.vars['componentName'], "Composant"
        )
        
        specs = {}
        for env_name in self.vars['targetEnvironments']:
            env = YamlParser.find_by_name(
                environments, env_name, "Environnement"
            )
            specs[env_name] = build_application_spec(
                component_config=component,
                env_config=env,
                image_tag=self.vars['imageTag'],
                release_id=self.vars.get('releaseId', 'standalone'),
                owner=self.vars.get('releaseOwner', 'dai-release')
            )
        
        self._update_vars({'argocdAppSpecs': specs})

    def step_10_create_argocd_apps(self):
        """Étape 3.2: Créer/mettre à jour les apps ArgoCD."""
        from scripts.argocd.create_application import (
            create_applications_batch
        )
        
        clients = self._get_argocd_clients()
        
        results = create_applications_batch(
            argocd_clients=clients,
            app_specs_by_env=self.vars['argocdAppSpecs'],
            dry_run=self.vars.get('dryRun', False)
        )
        
        self._update_vars({'argocdCreateResults': results})

    def step_11_sync_argocd(self):
        """Étape 3.3: Synchroniser les apps (envs manuels)."""
        from scripts.argocd.sync_application import sync_all_applications
        from scripts.common import YamlParser
        
        environments = YamlParser.extract_environments(
            self.vars['environmentsYaml']
        )
        
        clients = self._get_argocd_clients()
        
        app_names = {}
        env_configs = {}
        for env in environments:
            if env['name'] in self.vars['targetEnvironments']:
                app_names[env['name']] = "{}-{}".format(
                    self.vars['componentName'], env['name']
                )
                env_configs[env['name']] = env
        
        results = sync_all_applications(
            argocd_clients=clients,
            app_names_by_env=app_names,
            env_configs=env_configs,
            dry_run=self.vars.get('dryRun', False)
        )
        
        self._update_vars({'syncResults': results})

    # =========================================================
    # PHASE 4: VÉRIFICATION
    # =========================================================

    def step_12_wait_sync(self):
        """Étape 4.1: Attendre la synchronisation."""
        from scripts.argocd.wait_for_sync import (
            wait_for_all_applications
        )
        
        if self.vars.get('dryRun', False):
            self._update_vars({
                'waitResults': {},
                'allHealthy': True
            })
            return
        
        clients = self._get_argocd_clients()
        app_names = {}
        
        for env_name in self.vars['targetEnvironments']:
            app_names[env_name] = "{}-{}".format(
                self.vars['componentName'], env_name
            )
        
        results, all_success = wait_for_all_applications(
            argocd_clients=clients,
            app_names_by_env=app_names,
            timeout=300,
            poll_interval=15
        )
        
        self._update_vars({
            'waitResults': results,
            'allHealthy': all_success
        })

    def step_13_health_check(self):
        """Étape 4.2: Health checks applicatifs."""
        from scripts.argocd.health_check import check_application_health
        from scripts.common import YamlParser
        
        components = YamlParser.extract_components(
            self.vars['componentsYaml']
        )
        environments = YamlParser.extract_environments(
            self.vars['environmentsYaml']
        )
        
        component = YamlParser.find_by_name(
            components, self.vars['componentName'], "Composant"
        )
        
        results = check_application_health(
            component_config=component,
            env_configs=environments,
            target_environments=self.vars['targetEnvironments']
        )
        
        self._update_vars({'healthCheckResults': results})

    # =========================================================
    # PHASE 5: REPORTING
    # =========================================================

    def step_14_generate_report(self):
        """Étape 5.1: Générer le rapport."""
        from scripts.reporting.generate_report import (
            generate_deployment_report
        )
        
        result = generate_deployment_report(
            component_name=self.vars['componentName'],
            component_config=self.vars.get('componentConfig', {}),
            image_tag=self.vars['imageTag'],
            target_environments=self.vars['targetEnvironments'],
            deployment_results=self.vars.get('argocdCreateResults', {}),
            wait_results=self.vars.get('waitResults', {}),
            health_results=self.vars.get('healthCheckResults', {}),
            release_metadata={
                'releaseId': self.vars.get('releaseId', 'N/A'),
                'owner': self.vars.get('releaseOwner', 'N/A')
            }
        )
        
        self._update_vars({
            'deploymentReport': result['report_text'],
            'overallSuccess': result['overall_success']
        })

    def step_15_notify(self):
        """Étape 5.2: Envoyer les notifications."""
        from scripts.reporting.notify import send_slack_notification
        
        webhook_url = self.vars.get('slackWebhookUrl', '')
        
        send_slack_notification(
            webhook_url=webhook_url,
            component_name=self.vars['componentName'],
            image_tag=self.vars['imageTag'],
            target_environments=self.vars['targetEnvironments'],
            overall_success=self.vars.get('overallSuccess', False),
            release_id=self.vars.get('releaseId', 'N/A'),
            report_text=self.vars.get('deploymentReport', '')
        )

    def step_16_create_tag(self):
        """Étape 5.3: Créer le tag GitLab."""
        from scripts.gitlab.create_tag import create_deployment_tag
        
        client = self._get_gitlab_client()
        create_deployment_tag(
            gitlab_client=client,
            project_id=self.vars['gitlabProjectId'],
            component_name=self.vars['componentName'],
            image_tag=self.vars['imageTag'],
            target_environments=self.vars['targetEnvironments'],
            release_id=self.vars.get('releaseId', 'standalone')
        )

    # =========================================================
    # HELPERS
    # =========================================================

    def _get_gitlab_client(self):
        """Obtient un client GitLab."""
        from scripts.gitlab.client import GitLabClient
        
        if self.config_api:
            servers = self.config_api.searchByTypeAndTitle(
                "gitlab.Server", "GitLab Server"
            )
            return GitLabClient.from_dai_server(servers[0])
        else:
            # Standalone mode
            return GitLabClient(
                base_url=self.vars.get(
                    'gitlabUrl', 'https://gitlab.company.com'
                ),
                private_token=self.vars.get('gitlabToken', ''),
                ssl_verify=False
            )

    def _get_argocd_clients(self):
        """Obtient les clients ArgoCD par environnement."""
        from scripts.argocd.client import ArgoCDClient
        from scripts.common import YamlParser
        
        environments = YamlParser.extract_environments(
            self.vars['environmentsYaml']
        )
        
        clients = {}
        for env in environments:
            if env['name'] in self.vars['targetEnvironments']:
                if self.config_api:
                    servers = self.config_api.searchByTypeAndTitle(
                        "argocd.Server", env['argocdServer']
                    )
                    if servers:
                        clients[env['name']] = (
                            ArgoCDClient.from_dai_server(servers[0])
                        )
                else:
                    # Standalone mode
                    clients[env['name']] = ArgoCDClient(
                        base_url=self.vars.get(
                            'argocdUrl_{}'.format(env['name']), ''
                        ),
                        auth_token=self.vars.get(
                            'argocdToken_{}'.format(env['name']), ''
                        )
                    )
        
        return clients

    def run_full_pipeline(self):
        """Exécute le pipeline complet."""
        steps = [
            ("1.1 - Read Components", self.step_01_read_components),
            ("1.2 - Read Environments", self.step_02_read_environments),
            ("1.3 - Validate Config", self.step_03_validate),
            ("1.4 - Build Matrix", self.step_04_build_matrix),
            ("2.1 - Create Branch", self.step_05_create_branch),
            ("2.2 - Update Values", self.step_06_update_values),
            ("2.3 - Create MR", self.step_07_create_mr),
            ("2.4 - Merge MR", self.step_08_merge_mr),
            ("3.1 - Build ArgoCD Specs", self.step_09_build_argocd_specs),
            ("3.2 - Create ArgoCD Apps", self.step_10_create_argocd_apps),
            ("3.3 - Sync ArgoCD", self.step_11_sync_argocd),
            ("4.1 - Wait Sync", self.step_12_wait_sync),
            ("4.2 - Health Check", self.step_13_health_check),
            ("5.1 - Generate Report", self.step_14_generate_report),
            ("5.2 - Notify", self.step_15_notify),
            ("5.3 - Create Tag", self.step_16_create_tag),
        ]
        
        print("\n" + "=" * 70)
        print("🚀 DÉMARRAGE DU PIPELINE GITOPS")
        print("=" * 70 + "\n")
        
        for step_name, step_func in steps:
            print("\n>>> Étape: {} <<<\n".format(step_name))
            try:
                step_func()
                print("✅ {} terminée\n".format(step_name))
            except Exception as e:
                print("❌ {} échouée: {}\n".format(step_name, str(e)))
                raise
        
        print("\n" + "=" * 70)
        print("🏁 PIPELINE TERMINÉ")
        print("=" * 70 + "\n")
        
        return self._results