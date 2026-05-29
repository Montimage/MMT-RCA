"""
Scenario definitions for the MMT-RCA sample data simulator.

Each scenario describes the statistical profile (mean ± stdev) of a monitored
system under a specific condition.  The simulator draws observations from these
distributions using Gaussian noise.

Metrics (all normalised to meaningful operational units):
  cpu          CPU utilisation  [0–1]
  ram          RAM free ratio   [0–1]  (low = memory pressure)
  nb_conn      Active connections
  ms_delay     Message round-trip delay [ms]
  recv_rate    Messages received per second
  pub_rate     Messages published per second
  disk         Disk usage ratio [0–1]
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Scenario:
    name: str
    label: str
    description: str
    event_type: str          # "NORMAL" | "INCIDENT"
    # --- metric means ---
    cpu_mean: float
    ram_mean: float          # free RAM ratio; low = trouble
    nb_conn_mean: float
    ms_delay_mean: float
    recv_rate_mean: float
    pub_rate_mean: float
    disk_mean: float
    # --- noise (stdev) ---
    cpu_std: float = 0.03
    ram_std: float = 0.03
    nb_conn_std: float = 8.0
    ms_delay_std: float = 25.0
    recv_rate_std: float = 8.0
    pub_rate_std: float = 7.0
    disk_std: float = 0.02

    def metrics(self) -> dict:
        return {
            "cpu": self.cpu_mean,
            "ram": self.ram_mean,
            "nb_conn": self.nb_conn_mean,
            "ms_delay": self.ms_delay_mean,
            "recv_rate": self.recv_rate_mean,
            "pub_rate": self.pub_rate_mean,
            "disk": self.disk_mean,
        }

    def stdevs(self) -> dict:
        return {
            "cpu": self.cpu_std,
            "ram": self.ram_std,
            "nb_conn": self.nb_conn_std,
            "ms_delay": self.ms_delay_std,
            "recv_rate": self.recv_rate_std,
            "pub_rate": self.pub_rate_std,
            "disk": self.disk_std,
        }


# ---------------------------------------------------------------------------
# Scenario catalogue
# ---------------------------------------------------------------------------

SCENARIOS: dict[str, Scenario] = {

    "normal": Scenario(
        name="normal",
        label="Normal operation",
        description="Baseline system state under normal load. All metrics within expected ranges.",
        event_type="NORMAL",
        cpu_mean=0.35,
        ram_mean=0.55,       # ~55% free RAM
        nb_conn_mean=75.0,
        ms_delay_mean=180.0,
        recv_rate_mean=95.0,
        pub_rate_mean=88.0,
        disk_mean=0.50,
    ),

    "dos": Scenario(
        name="dos",
        label="DoS attack — connection flood",
        description=(
            "Distributed Denial of Service via connection flooding. "
            "Hundreds of malicious connections saturate the broker, "
            "causing extreme message delay and near-zero legitimate receive rate. "
            "Root cause: external DDoS targeting the MQTT broker."
        ),
        event_type="INCIDENT",
        cpu_mean=0.93,
        ram_mean=0.30,       # memory pressure from flood
        nb_conn_mean=530.0,  # ~7× normal
        ms_delay_mean=1900.0,
        recv_rate_mean=4.0,  # almost nothing getting through
        pub_rate_mean=360.0, # attackers publishing at high rate
        disk_mean=0.55,
        cpu_std=0.04,
        nb_conn_std=45.0,
        ms_delay_std=180.0,
        recv_rate_std=2.0,
        pub_rate_std=35.0,
    ),

    "malware": Scenario(
        name="malware",
        label="Malware — stealthy C2 beacon",
        description=(
            "Malware performing covert command-and-control beaconing. "
            "CPU elevated due to cryptomining side-effect. "
            "Slightly abnormal connection and traffic patterns. "
            "Root cause: compromised gateway node running malware."
        ),
        event_type="INCIDENT",
        cpu_mean=0.76,       # elevated by crypto-mining
        ram_mean=0.35,
        nb_conn_mean=112.0,  # slightly elevated (C2 channels)
        ms_delay_mean=270.0,
        recv_rate_mean=145.0,
        pub_rate_mean=138.0, # slightly elevated exfiltration
        disk_mean=0.62,      # logs or payload files accumulating
        cpu_std=0.04,
        nb_conn_std=12.0,
        recv_rate_std=15.0,
        pub_rate_std=14.0,
        disk_std=0.03,
    ),

    "traffic_delay": Scenario(
        name="traffic_delay",
        label="Network congestion — upstream link failure",
        description=(
            "Upstream network link partially degraded or failed. "
            "Message latency extremely high. Receive rate collapsed. "
            "CPU and connections appear normal — problem is outside the gateway. "
            "Root cause: ISP or upstream router issue."
        ),
        event_type="INCIDENT",
        cpu_mean=0.38,       # CPU normal — not our fault
        ram_mean=0.53,
        nb_conn_mean=78.0,   # connections normal
        ms_delay_mean=2600.0,  # ~14× normal
        recv_rate_mean=10.0, # almost nothing arriving
        pub_rate_mean=92.0,
        disk_mean=0.51,
        ms_delay_std=250.0,
        recv_rate_std=4.0,
    ),

    "resource_exhaustion": Scenario(
        name="resource_exhaustion",
        label="Resource exhaustion — memory leak",
        description=(
            "Memory leak causing gradual RAM exhaustion. "
            "CPU pegged as OS thrashes swap. Disk filling with crash dumps. "
            "Performance degrading across all metrics. "
            "Root cause: application-level memory leak in gateway firmware."
        ),
        event_type="INCIDENT",
        cpu_mean=0.97,
        ram_mean=0.03,       # nearly out of free RAM
        nb_conn_mean=82.0,
        ms_delay_mean=680.0,
        recv_rate_mean=55.0, # degraded
        pub_rate_mean=50.0,
        disk_mean=0.88,      # swap + dumps eating disk
        cpu_std=0.01,
        ram_std=0.01,
        ms_delay_std=90.0,
        recv_rate_std=12.0,
    ),
}

DEFAULT_SCENARIO = "normal"
