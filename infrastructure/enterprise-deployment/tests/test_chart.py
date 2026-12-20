"""Checks the Helm chart without Helm: fills in the values with a tiny stand-in for Helm's templating,
then checks that every file is valid YAML and that the pieces refer to each other correctly.
This does NOT replace `helm lint` or `helm template`. Run those too if you have Helm."""
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
CHART = ROOT / "chart" / "deskhand"


def lookup(values: dict, path: str):
    node = values
    for part in path.split(".")[2:]:  # drop the leading "" and "Values"
        node = node[part]
    return node


def render(text: str, values: dict) -> str:
    def block(match):
        return match.group(2) if lookup(values, match.group(1)) else ""
    text = re.sub(r"\{\{-? if (\.Values[\w.]+) \}\}(.*?)\{\{-? end \}\}", block, text, flags=re.S)

    def expr(match):
        body = match.group(1).strip()
        quote = body.endswith("| quote")
        body = body.removesuffix("| quote").strip()
        if body.startswith("printf"):
            parts = re.findall(r"\.Values[\w.]+", body)
            value = "|".join(str(lookup(values, p)) for p in parts)
        else:
            value = lookup(values, body)
        return f'"{value}"' if quote else str(value)
    rendered = re.sub(r"\{\{(.*?)\}\}", expr, text)
    assert "{{" not in rendered, "template syntax the stand-in does not understand"
    return rendered


def documents(enabled: bool) -> list[dict]:
    values = yaml.safe_load((CHART / "values.yaml").read_text())
    values["networkPolicy"]["enabled"] = enabled
    docs = []
    for path in sorted((CHART / "templates").glob("*.yaml")):
        docs += [d for d in yaml.safe_load_all(render(path.read_text(), values)) if d]
    return docs


class ChartTest(unittest.TestCase):
    def test_every_template_is_valid_yaml(self):
        kinds = [d["kind"] for d in documents(False)]
        self.assertEqual(kinds.count("Deployment"), 5)
        self.assertEqual(kinds.count("Service"), 5)
        self.assertNotIn("NetworkPolicy", kinds)
        self.assertEqual([d["kind"] for d in documents(True)].count("NetworkPolicy"), 7)

    def test_every_service_selects_a_deployment(self):
        docs = documents(False)
        pod_labels = [d["spec"]["template"]["metadata"]["labels"] for d in docs if d["kind"] == "Deployment"]
        for service in (d for d in docs if d["kind"] == "Service"):
            selector = service["spec"]["selector"]
            self.assertTrue(any(selector.items() <= labels.items() for labels in pod_labels), service["metadata"]["name"])

    def test_deployments_select_their_own_pods(self):
        for d in (d for d in documents(False) if d["kind"] == "Deployment"):
            self.assertEqual(d["spec"]["selector"]["matchLabels"], d["spec"]["template"]["metadata"]["labels"])

    def test_names_used_in_settings_exist_as_services(self):
        docs = documents(False)
        services = {d["metadata"]["name"] for d in docs if d["kind"] == "Service"}
        config = next(d for d in docs if d["kind"] == "ConfigMap")["data"]
        secret = next(d for d in docs if d["kind"] == "Secret")["stringData"]
        self.assertIn(config["TEMPORAL_ADDRESS"].split(":")[0], services)
        self.assertIn(re.search(r"//([\w-]+):", config["MODEL_URL"]).group(1), services)
        self.assertIn(re.search(r"@([\w-]+):", secret["DATABASE_URL"]).group(1), services)

    def test_network_policies_select_real_components(self):
        docs = documents(True)
        components = {d["spec"]["template"]["metadata"]["labels"]["app.kubernetes.io/component"] for d in docs if d["kind"] == "Deployment"}
        for policy in (d for d in docs if d["kind"] == "NetworkPolicy"):
            wanted = policy["spec"]["podSelector"].get("matchLabels", {}).get("app.kubernetes.io/component")
            if wanted:
                self.assertIn(wanted, components)

    def test_worker_may_not_reach_the_outside_world(self):
        worker = next(d for d in documents(True) if d["metadata"]["name"] == "deskhand-worker" and d["kind"] == "NetworkPolicy")
        namespaces = [peer["namespaceSelector"]["matchLabels"]["kubernetes.io/metadata.name"]
                      for rule in worker["spec"]["egress"] for peer in rule["to"] if "namespaceSelector" in peer]
        self.assertEqual(namespaces, ["customer-systems"])

    def test_customer_manifest_is_valid_and_uses_the_same_token(self):
        docs = [d for d in yaml.safe_load_all((ROOT / "customer" / "customer-systems.yaml").read_text()) if d]
        token = next(d for d in docs if d["kind"] == "Secret")["stringData"]["CUSTOMER_API_TOKEN"]
        values = yaml.safe_load((CHART / "values.yaml").read_text())
        self.assertEqual(token, values["customer"]["apiToken"])
        self.assertEqual({d["metadata"]["name"] for d in docs if d["kind"] == "Namespace"}, {"customer-systems", "outside-world"})

    def test_kind_config_is_valid(self):
        kind = yaml.safe_load((ROOT / "kind-config.yaml").read_text())
        ports = {p["containerPort"] for p in kind["nodes"][0]["extraPortMappings"]}
        values = yaml.safe_load((CHART / "values.yaml").read_text())
        self.assertEqual(ports, {values["api"]["nodePort"], values["temporal"]["uiNodePort"]})


if __name__ == "__main__":
    sys.exit(unittest.main())
