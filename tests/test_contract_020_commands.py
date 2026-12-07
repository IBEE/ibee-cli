"""Contract 0.18.1 to 0.20.0: Kubernetes access, kubeconfigs, registries, the HA tier upgrade
and Optimize, the cluster delete choices and the kubeconfig options."""

from __future__ import annotations

import json

from _net_fixtures import TS, WS, run

C = "019abcd0-1234-7000-8000-000000000001"
R = "6a1f0c3e-2b7d-4e59-8f10-3c4d5e6f7a8b"
BASE = f"kubernetes/clusters/{C}"
OPERATION = {"id": "op1", "kind": "delete_cluster", "state": "pending", "cluster_id": C,
             "created_at": TS, "updated_at": TS}
CLUSTER = {"id": C, "name": "web", "state": "running", "site_id": "s1", "kubernetes_version": "v1.37.1", "tier": "ha",
           "upgraded_from_standard": True, "network_mode": "create", "connectivity": "nat",
           "endpoint": {"address": "10.0.0.1", "api_port": 6443}, "node_pools": [],
           "optimize": {"enabled": True, "changed_at": TS}, "created_at": TS, "updated_at": TS}
ACCEPTED = {"operation": OPERATION, "cluster": CLUSTER}
DELETED = (202, {**ACCEPTED, "deletion": {"resource_id": C, "state": "deleting"}})
GRANT = {"id": "g1", "name": "laptop", "user_id": "1042", "role": "read", "created_at": TS,
         "expires_at": "2026-09-08T10:00:00Z", "revoked_at": None, "revoke_reason": None, "status": "active",
         "removing": False}
ACCESS = {"owner_user_id": "1001", "mode": "members", "members": [{"user_id": "1042", "role": "read"}],
          "caller": {"user_id": "1001", "can_manage": True, "max_role": "admin"}, "revoked": 0}


def test_delete_choices_are_options_of_their_own(gw) -> None:
    gw.on("DELETE", BASE, DELETED)
    result = run(["kubernetes", "delete", C, "--vpc", "--nat-gateway", "--load-balancer", "lb-1",
                  "--load-balancer", "lb-2", "--volume", "vol-1", "--yes"])
    assert result.exit_code == 0, result.output
    call = gw.last("DELETE", BASE)
    assert call.json == {"delete": {"vpc": True, "nat_gateway": True, "load_balancers": ["lb-1", "lb-2"],
                                    "volumes": ["vol-1"]}}
    assert call.headers["idempotency-key"]
    assert json.loads(result.output)["deletion"]["state"] == "deleting"


def test_delete_all_is_sent_alone_as_given(gw) -> None:
    gw.on("DELETE", BASE, DELETED)
    assert run(["kubernetes", "delete", C, "--all", "--yes"]).exit_code == 0
    assert gw.last("DELETE", BASE).json == {"delete": {"all": True}}


def test_delete_options_are_set_on_top_of_the_json(gw) -> None:
    gw.on("DELETE", BASE, DELETED)
    assert run(["kubernetes", "delete", C, "--delete", '{"vpc": true, "volumes": ["old"]}',
                "--volume", "vol-1", "--yes"]).exit_code == 0
    assert gw.last("DELETE", BASE).json == {"delete": {"vpc": True, "volumes": ["vol-1"]}}


def test_delete_without_choices_sends_none(gw) -> None:
    gw.on("DELETE", BASE, DELETED)
    assert run(["kubernetes", "delete", C, "--yes"]).exit_code == 0
    assert "delete" not in (gw.last("DELETE", BASE).json or {})


def test_delete_options_need_a_json_object(gw) -> None:
    result = run(["kubernetes", "delete", C, "--delete", "[1]", "--volume", "vol-1", "--yes"])
    assert result.exit_code == 2
    assert "--delete must be a JSON object" in result.output
    assert gw.calls == []


def test_kubeconfig_options_reach_the_body(gw) -> None:
    answer = {**GRANT, "filename": "web-laptop.kubeconfig", "kubeconfig": "apiVersion: v1\n"}
    gw.on("POST", f"{BASE}/kubeconfig", answer)
    result = run(["kubernetes", "kubeconfig", C, "--name", "laptop", "--role", "read", "--expires-in-days", "7"])
    assert result.exit_code == 0, result.output
    assert gw.last("POST", f"{BASE}/kubeconfig").json == {"name": "laptop", "role": "read", "expires_in_days": 7}
    assert json.loads(result.output)["id"] == "g1"  # the answer, as before 0.18.1


def test_access_kubeconfigs_registries_tier_optimize_and_usage(gw) -> None:
    gw.on("GET", f"{BASE}/access", ACCESS)
    gw.on("PUT", f"{BASE}/access", {**ACCESS, "revoked": 2})
    gw.on("GET", f"{BASE}/kubeconfigs", {"items": [GRANT], "can_manage": True})
    gw.on("DELETE", f"{BASE}/kubeconfigs/g1", {**GRANT, "status": "revoked",
                                               "deletion": {"resource_id": "g1", "state": "revoked"}})
    gw.on("GET", f"{BASE}/registries", {"items": [{"id": "a1", "registry_id": R, "registry_name": "team",
                                                   "state": "attached", "created_at": TS, "updated_at": TS}]})
    gw.on("POST", f"{BASE}/registries", (202, ACCEPTED))
    gw.on("DELETE", f"{BASE}/registries/{R}", (202, {**ACCEPTED, "deletion": {"resource_id": R, "state": "detaching"}}))
    gw.on("POST", f"{BASE}/tier", (202, ACCEPTED))
    gw.on("POST", f"{BASE}/optimize", (202, ACCEPTED))
    gw.on("DELETE", f"{BASE}/optimize", (202, ACCEPTED))
    gw.on("GET", f"{BASE}/optimization", {"cluster_id": C, "generated_at": TS, "optimize": {"enabled": True},
                                          "collection": {"state": "collecting", "day": 1, "days_required": 7},
                                          "workloads": [], "node_fit": {"status": "collecting"}, "pools": []})
    usage = f"{BASE}/optimization/workloads/shop/Deployment/web/usage"
    gw.on("GET", usage, {"cluster_id": C, "namespace": "shop", "kind": "Deployment", "name": "web",
                         "generated_at": TS, "containers": [],
                         "window": {"days": 3, "from": TS, "to": TS, "step_seconds": 3600}})
    for argv in (
        ["access", "get", C],
        ["access", "set", C, "--mode", "members", "--members", '[{"user_id": "1042", "role": "read"}]'],
        ["kubeconfigs", "list", C],
        ["kubeconfigs", "revoke", C, "g1", "--yes"],
        ["registries", "list", C],
        ["registries", "attach", C, "--registry-ids", R],
        ["registries", "detach", C, R, "--yes"],
        ["tier", C, "--tier", "ha", "--yes"],
        ["optimize", "on", C],
        ["optimize", "off", C, "--yes"],
        ["optimize", "show", C],
        ["workload-usage", C, "shop", "Deployment", "web", "--days", "3"],
    ):
        result = run(["kubernetes", *argv])
        assert result.exit_code == 0, (argv, result.output)
    assert [(c.method, c.path) for c in gw.calls] == [
        ("GET", f"{BASE}/access"), ("PUT", f"{BASE}/access"), ("GET", f"{BASE}/kubeconfigs"),
        ("DELETE", f"{BASE}/kubeconfigs/g1"), ("GET", f"{BASE}/registries"), ("POST", f"{BASE}/registries"),
        ("DELETE", f"{BASE}/registries/{R}"), ("POST", f"{BASE}/tier"), ("POST", f"{BASE}/optimize"),
        ("DELETE", f"{BASE}/optimize"), ("GET", f"{BASE}/optimization"), ("GET", usage),
    ]
    assert all(c.params.get("workspace_id") == [WS] for c in gw.calls)
    assert gw.calls[1].json == {"mode": "members", "members": [{"user_id": "1042", "role": "read"}]}
    assert gw.calls[5].json == {"registry_ids": [R]}
    assert gw.calls[7].json == {"tier": "ha"}
    assert gw.calls[11].params["days"] == ["3"]
    # The writes that declare Idempotency-Key get one from the SDK.
    assert all(gw.calls[i].headers.get("idempotency-key") for i in (5, 6, 7, 8, 9))
    assert all("idempotency-key" not in gw.calls[i].headers for i in (1, 3))


def test_tier_upgrade_asks_first(gw) -> None:
    result = run(["kubernetes", "tier", C, "--tier", "ha"], input="n\n")
    assert result.exit_code == 1 and "Aborted" in result.output
    assert gw.calls == []
