---
title: "Deploy the Dask Operator for Kubernetes on Jetstream2 and access it from JupyterHub"
date: '2026-08-19'
categories:
  - kubernetes
  - jetstream2
  - jupyterhub
  - dask
  - python
layout: post
---

This post describes how to deploy the [Dask Operator for Kubernetes](https://kubernetes.dask.org/) alongside a Helm-based JupyterHub installation on a Jetstream2 Kubernetes cluster (Magnum). The Operator provides a Kubernetes-native way to create and manage Dask clusters via custom resources, simplifying multi-tenant setups. Compared to Dask Gateway, it is more integrated into the Kubernetes ecosystem.

These commands target a Jetstream2 Magnum Kubernetes cluster with JupyterHub deployed with HTTPS following the JupyterHub on Jetstream2 series: [Deploy Kubernetes on Jetstream2 with Magnum and Cluster API](https://www.zonca.dev/posts/2026-08-20-kubernetes-jetstream2-magnum), [Install Traefik Ingress Controller](https://www.zonca.dev/posts/2026-08-20-kubernetes-jetstream2-traefik), [Deploy JupyterHub](https://www.zonca.dev/posts/2026-08-20-kubernetes-jetstream2-jupyterhub), and [Setup HTTPS with cert-manager](https://www.zonca.dev/posts/2026-08-20-kubernetes-jetstream2-certmanager). The upstream install docs are at <https://kubernetes.dask.org/en/latest/installing.html>; this is the condensed version aligned with the JupyterHub setup on Jetstream2.

## Versions tested

This tutorial was tested (2026-12-27) against:

- Kubernetes **1.33.2** (Magnum template `kubernetes-1-33-jammy-fixed-labels`)
- JupyterHub Helm chart **4.5.0** (JupyterHub 5.5.5)
- dask-kubernetes Operator & Python client **2026.3.0**
- dask / distributed **2026.11.0**
- jupyter-server-proxy **4.6.1**

## 1. Install the Dask Operator

Install the Operator (CRDs + controller) into its own namespace:

```bash
helm install \
  --repo https://helm.dask.org \
  --create-namespace \
  -n dask-operator \
  --generate-name \
  dask-kubernetes-operator
```

Helm prints the release name (for example, `dask-kubernetes-operator-1787187822`). Keep it if you plan to `upgrade` later instead of reinstalling.

## 2. Validate the controller

Confirm the controller pod comes up cleanly:

```bash
kubectl get pods -n dask-operator
```

If you do not see the pod, verify the CRDs are present:

```bash
kubectl get crds | grep dask
```

You should see `daskclusters`, `daskworkergroups`, `daskjobs`, and `daskautoscalers`:

```
daskautoscalers.kubernetes.dask.org
daskclusters.kubernetes.dask.org
daskjobs.kubernetes.dask.org
daskworkergroups.kubernetes.dask.org
```

> **Important**: apply the JupyterHub RBAC (next section) **before** starting a user notebook server, otherwise spawning fails with a `serviceaccount "dask-sa" not found` error.

## 3. Prepare a service account for JupyterHub

If you followed the previous posts, the `jupyterhub-deploy-kubernetes-jetstream` repository is already cloned in your home directory; run `git pull` inside it to make sure `dask_operator/` is present. Otherwise clone it first:

```bash
git clone https://github.com/zonca/jupyterhub-deploy-kubernetes-jetstream.git
```

Then, from the repository root, apply the RBAC manifest:

```bash
cd ~/jupyterhub-deploy-kubernetes-jetstream
kubectl apply -f dask_operator/dask_cluster_role.yaml
```

This creates a `dask-sa` ServiceAccount in the `jhub` namespace, a `dask-cluster-role` ClusterRole, and a binding so that user pods can create and manage Dask custom resources.

## 4. Configure JupyterHub

Apply it via the existing Helm deployment script. First edit `install_jhub.sh` in the deployment repository and add the extra `--values dask_operator/jupyterhub_config.yaml` flag to the `helm upgrade --install` line (alongside any other `--values` files you already use). Also add `--values dask_operator/jupyterhub_dask_dashboard_config.yaml` to enable the Dask dashboard proxy. Then run from the repository root:

```bash
bash install_jhub.sh
```

## 5. Create a Dask cluster from JupyterHub

From JupyterHub, start a new notebook server and open a Python notebook.

In the first cell, install `dask-kubernetes` (this ensures the Operator Python client is available inside the user environment):

```python
%pip install dask-kubernetes
```

> **Match the Dask image version to your notebook environment.** `%pip install dask-kubernetes` installs the Operator client but does not upgrade the `dask` and `distributed` packages already in the single-user image. The default `quay.io/jupyter/scipy-notebook:2025-11-10` image of the series ships `dask` and `distributed` 2025.11.0, so with it use `image="ghcr.io/dask/dask:2025.11.0"` in the next cell (check the version in your environment with `import distributed; print(distributed.__version__)`). The recommended image in step 8 ships 2026.11.0, which matches the example below.

If you want to avoid running `%pip install dask-kubernetes` every time a pod restarts, build your JupyterHub spawn image with `dask-kubernetes` already included so the dependency is available as soon as the notebook starts (see the recommended image below).

In the next cell, create a Dask cluster using the Operator. The `namespace` must match the JupyterHub namespace so the spawned pods are visible and accessible to the user environment:

```python
from dask_kubernetes.operator import KubeCluster

cluster = KubeCluster(
  name="my-dask-cluster",
  namespace="jhub",                 # important: JupyterHub namespace
  image="ghcr.io/dask/dask:2026.11.0",  # pin a version matching your client
)
cluster.scale(10)
```

The scheduler/worker image should be the official Dask image `ghcr.io/dask/dask` and its version should be close to the `distributed` version in your user environment to avoid a `VersionMismatchWarning`. Mixing very different versions leads to client/scheduler/worker incompatibilities that are hard to debug.

> **Tip**: If your user image is built on a different Python minor version than the Dask image (e.g., `scipy-notebook` uses Python 3.13, the recommended image in step 8 uses Python 3.14, while `ghcr.io/dask/dask:2026.11.0` ships Python 3.10), you may see a benign `VersionMismatchWarning` listing the `python` row plus helper libraries such as `numpy`, `pandas`, `cloudpickle`, `msgpack`, `toolz`, and `tornado`. As long as `dask` and `distributed` match, this is harmless and does not affect correctness.

Finally, display the cluster object to get a realtime view on the number of workers (the counts update as the workers start, so give it a few seconds after `cluster.scale`):

```python
cluster
```

You can see it scale with:

```bash
kubectl -n jhub get pods -l dask.org/component
```

## 6. Specify worker CPU and memory

Pass a `resources` dict directly to `KubeCluster`. This sets requests/limits for both the scheduler and the default worker group. Without requests (as in step 5) the scheduler packs all workers onto the existing node and the autoscaler does not add nodes; the requests below are what trigger node scale-up. This creates a second cluster named `my-dask-cluster-resources`, so close the step 5 cluster first with `cluster.close()` if it is still running. Then scale.

```python
from dask_kubernetes.operator import KubeCluster

cluster = KubeCluster(
  name="my-dask-cluster-resources",
  namespace="jhub",
  image="ghcr.io/dask/dask:2026.11.0",
  resources={
    "requests": {"cpu": "500m", "memory": "2Gi"},
    "limits": {"cpu": "500m", "memory": "2Gi"},
  },
  n_workers=0,  # start with zero, then scale explicitly
)
cluster.scale(5)  # create 5 workers with 500m CPU / 2Gi each
cluster
```

> **Choose requests that fit the node flavor.** The default `m3.small` Jetstream2 nodes have 2 vCPU and 6 GiB allocatable memory, and the system daemonsets already request a few millicores (5m CPU on a fresh node) while the single-user notebook pod itself reserves 1 CPU / 1 GiB with the default JupyterHub configuration. A pod requesting the full `cpu: "2"` can never be scheduled, not even on a brand-new node, and the autoscaler will not add a node for it: the scheduler stays `Pending`. Keep the requests below the free capacity of a fresh node (as in the example above) and check `kubectl describe node` under "Allocated resources" if unsure. With the values above the scheduler runs on the existing worker node and the autoscaler adds 3 extra nodes for the 5 workers (about 2 to 4 minutes until they are `Ready`).

> **Hint:** If the scheduler or some workers show as `Pending`, check the reason with `kubectl -n jhub describe pod -l dask.org/component=scheduler` (or select all pods of the cluster with `-l dask.org/cluster-name=<CLUSTER_NAME>`). If the event says `Insufficient cpu` or `Insufficient memory` and the autoscaler reports `max node group size reached`, the requested resources cannot fit the node budget: lower the requests or free capacity. If nodes are being added, on a fresh cluster the autoscaler needs a few minutes. Check with `kubectl -n jhub get pods -l dask.org/cluster-name=<CLUSTER_NAME>` — once the scheduler is `Running`, continue.

Different sizes? Add another worker group with its own resources:

```python
cluster.add_worker_group(
  name="highmem",
  n_workers=1,
  resources={"requests": {"memory": "4Gi"}, "limits": {"memory": "4Gi"}},
)
cluster.scale(1, worker_group="highmem")  # scale that group
```

On `m3.small` nodes (about 6 GiB allocatable memory) a 4Gi worker needs a node of its own: the single-user notebook pod, the system daemonsets, and the 2Gi default workers already reserve most of every other node, and two 4Gi workers cannot share one node. The example asks for one highmem worker because, with the 5 default workers from the previous block still running, the cluster is already using 4 of the 5 worker nodes allowed by the Magnum tutorial's `max_node_count=5` label; the autoscaler can add the fifth node for one 4Gi worker. With `n_workers=2` the second highmem worker stays `Pending` with `Insufficient memory` and the cluster-autoscaler event `NotTriggerScaleUp ... max node group size reached`. To run two, free a node first (for example `cluster.scale(2, worker_group="default")`) or create the cluster with a higher `MAX_NODE_COUNT` as described in the [Magnum tutorial](https://www.zonca.dev/posts/2026-08-20-kubernetes-jetstream2-magnum).

Use `cluster.scale(N, worker_group="groupname")` to change replicas for a specific group later.

Notice that if you have the Kubernetes Autoscaler enabled in your cluster (as in [the Magnum tutorial](https://www.zonca.dev/posts/2026-08-20-kubernetes-jetstream2-magnum)), it will automatically scale the number of nodes to accommodate the requested resources.

When you are done with the cluster, shut it down cleanly:

```python
cluster.close()
```

## 7. Run distributed work and connect with the Client

```python
from distributed import Client
import dask.array as da

client = Client(cluster)

x = da.random.random((10000, 10000), chunks=(1000, 1000))
x.sum().compute()
```

After you are done, close both the client and the cluster:

```python
client.close()
cluster.close()
```

## 8. Access the Dask dashboard

One of the most important features of Dask is its dashboard, which provides real-time insight into distributed calculations. To visualize the Dask dashboard from within JupyterHub, we need to use `jupyter-server-proxy`.

A critical point is that `jupyter-server-proxy` must be baked into the single-user Docker image that JupyterHub spawns. This is because the proxy needs to be available when the user's pod starts. Installing it with `%pip install` inside a running notebook will not work, as the server-proxy components are not loaded dynamically.

Make sure `install_jhub.sh` also passes `--values dask_operator/jupyterhub_dask_dashboard_config.yaml` to the `helm upgrade --install` command so JupyterHub is configured to expose the Dask dashboard through the proxy (step 4 adds it).

I maintain an example single-user image derived from Jupyter's `scipy-notebook` that includes `jupyter-server-proxy`, `dask`, and `dask-kubernetes` at current versions. The repository is [github.com/zonca/jupyterhub-dask-docker-image](https://github.com/zonca/jupyterhub-dask-docker-image), and the image is automatically built with GitHub Actions and hosted on the GitHub Container Registry.

The list of available image tags is at [github.com/zonca/jupyterhub-dask-docker-image/pkgs/container/jupyterhub-dask-docker-image](https://github.com/zonca/jupyterhub-dask-docker-image/pkgs/container/jupyterhub-dask-docker-image).

If you want the simplest maintenance flow for your own image, start from the [custom template and just edit `requirements.txt`; a GitHub Actions workflow will rebuild and publish automatically](https://www.zonca.dev/posts/2025-12-01-custom-jupyterhub-docker-image).

The default `scipy-notebook` image used by the series does not include `jupyter-server-proxy`, so for the dashboard to work you need to switch to an image that has it, such as the example one below.

To use one of these images in your JupyterHub deployment, update your `config_standard_storage.yaml` file for the JupyterHub Helm chart:

```yaml
singleuser:
  image:
    name: ghcr.io/zonca/jupyterhub-dask-docker-image
    tag: "latest"
```

> **Pin the tag for reproducibility** — replace `latest` with the dated tag (e.g. `2026-12-28-3be1bf0`) listed in the registry after you verify it works on your deployment.

Apply the new configuration and recreate your user server so the pod picks up the new image:

```bash
bash install_jhub.sh
```

In JupyterHub, open the Hub control panel (File > Hub Control Panel in JupyterLab), click **Stop My Server**, then start it again. The image is only read when the user pod is created, so an already running server keeps the old image without `jupyter-server-proxy` and the dashboard proxy returns 404.

Once the new server is running, create a `KubeCluster` and print the `cluster` object in your notebook: it will include a clickable link to the Dask dashboard. The link has this format:

```
/user/YOURUSER/proxy/my-dask-cluster-scheduler.jhub:8787/status
```

This lets you access the dashboard and monitor your Dask cluster's activity in real time.
