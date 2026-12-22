/**
 * LuckyGo 準點定時觸發器（Cloudflare Worker Cron Triggers -> GitHub workflow_dispatch）
 *
 * 解決 GitHub Actions 免費版原生 `schedule` 常延遲 8～15 小時的問題：
 * 由 Cloudflare Cron 準時在指定台灣時間觸發，立即呼叫 GitHub REST API 啟動 workflow_dispatch。
 *
 * 必設加密環境變數 (Worker Secret)：
 *   - GH_TOKEN: 具備 repo + workflow 權限的 GitHub Personal Access Token
 */

const POST_WORKFLOWS = [
  "threads-ritual.yml",
  "fb-ritual.yml",
  "ig-ritual.yml",
];

function getTaiwanParts(timestampMs) {
  const tw = new Date(timestampMs + 8 * 60 * 60 * 1000);
  return {
    year: tw.getUTCFullYear(),
    month: tw.getUTCMonth() + 1,
    day: tw.getUTCDate(),
    dow: tw.getUTCDay(), // 0=Sun, 1=Mon, ..., 4=Thu
    hour: tw.getUTCHours(),
    minute: tw.getUTCMinutes(),
  };
}

async function dispatchWorkflow(env, workflowFile, inputs = null) {
  const owner = env.GITHUB_OWNER || "sheldonchuang";
  const repo = env.GITHUB_REPO || "lucky-draw-tw";
  const ref = env.GITHUB_REF || "main";
  const url = `https://api.github.com/repos/${owner}/${repo}/actions/workflows/${workflowFile}/dispatches`;

  const body = { ref };
  if (inputs) {
    body.inputs = inputs;
  }

  const token = String(env.GH_TOKEN || "").trim();
  const res = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "luckygo-cron-dispatcher",
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Dispatch ${workflowFile} failed (${res.status}): ${text}`);
  }
  return { workflow: workflowFile, inputs, status: res.status };
}

function resolveTargetsForCron(cron, scheduledTimeMs) {
  const tw = getTaiwanParts(scheduledTimeMs);

  if (cron === "0 0,16 * * *") {
    return { tw, tasks: [{ workflow: "daily-update.yml", inputs: null }] };
  }
  if (cron === "30 5 * * *") {
    return { tw, tasks: [{ workflow: "threads-patrol.yml", inputs: { dry_run: "false" } }] };
  }

  const pillars = [];
  if (cron === "30 3 * * TUE,WED" || cron === "30 3 * * 2,3") {
    pillars.push("daily");
  } else if (cron === "0 12 * * *") {
    // 每日台灣時間 20:00 檢查：每月 28 號發 m28、週四發 thu（撞期兩者皆發）
    if (tw.day === 28) pillars.push("m28");
    if (tw.dow === 4) pillars.push("thu");
  } else if (cron === "30 12 * * SUN" || cron === "30 12 * * 0") {
    pillars.push("sun");
  }

  const tasks = [];
  for (const pillar of pillars) {
    for (const wf of POST_WORKFLOWS) {
      tasks.push({
        workflow: wf,
        inputs: { pillar, dry_run: "false", dedup: "true" },
      });
    }
  }
  return { tw, tasks };
}

export default {
  async scheduled(event, env, ctx) {
    if (!env.GH_TOKEN) {
      console.error("Missing GH_TOKEN secret in Cloudflare Worker");
      return;
    }

    const { tw, tasks } = resolveTargetsForCron(event.cron, event.scheduledTime || Date.now());
    if (tasks.length === 0) {
      console.log(`[skip] cron=${event.cron} TW=${tw.year}-${tw.month}-${tw.day} ${tw.hour}:${tw.minute}`);
      return;
    }

    const runAll = Promise.allSettled(
      tasks.map((t) => dispatchWorkflow(env, t.workflow, t.inputs))
    ).then((results) => {
      const failures = [];
      for (const r of results) {
        if (r.status === "fulfilled") {
          console.log("[ok]", JSON.stringify(r.value));
        } else {
          const msg = r.reason?.message || String(r.reason);
          console.error("[err]", msg);
          failures.push(msg);
        }
      }
      if (failures.length > 0) {
        throw new Error(`Dispatch failures (${failures.length}): ${failures.join(" | ")}`);
      }
    });

    ctx.waitUntil(runAll);
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    const tw = getTaiwanParts(Date.now());
    const token = String(env.GH_TOKEN || "").trim();
    let ghCheck = undefined;
    if (url.searchParams.get("check") === "gh" && token) {
      try {
        const r = await fetch("https://api.github.com/repos/" + (env.GITHUB_OWNER || "sheldonchuang") + "/" + (env.GITHUB_REPO || "lucky-draw-tw") + "/actions/workflows", {
          headers: {
            Authorization: `Bearer ${token}`,
            Accept: "application/vnd.github+json",
            "User-Agent": "luckygo-cron-dispatcher",
            "X-GitHub-Api-Version": "2022-11-28",
          },
        });
        ghCheck = {
          ok: r.ok,
          status: r.status,
          scopes: r.headers.get("x-oauth-scopes") || "(fine-grained/none)",
        };
      } catch (e) {
        ghCheck = { ok: false, error: e?.message || String(e) };
      }
    }
    return Response.json({
      service: "luckygo-cron-dispatcher",
      ghTokenConfigured: Boolean(token),
      ghCheck,
      taiwanTime: `${tw.year}-${String(tw.month).padStart(2, "0")}-${String(tw.day).padStart(2, "0")} ${String(tw.hour).padStart(2, "0")}:${String(tw.minute).padStart(2, "0")}`,
      crons: [
        "0 0,16 * * * (TW 08:00 / 00:00 -> daily-update.yml)",
        "30 3 * * TUE,WED (TW Tue/Wed 11:30 -> daily)",
        "30 5 * * * (TW 13:30 -> threads-patrol.yml)",
        "0 12 * * * (TW 20:00 -> Thu=thu, 28th=m28)",
        "30 12 * * SUN (TW Sun 20:30 -> sun)",
      ],
      note: url.pathname === "/health" ? "healthy" : "ok",
    });
  },
};
