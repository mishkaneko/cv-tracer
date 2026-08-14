/**
 * CV Tracer bookmarklet source (readable).
 * Minified one-liner lives in README — keep both in sync when editing.
 *
 * JobsDB note:
 * Drawer pages often keep the listing URL/title. We:
 * 1) find the open drawer
 * 2) extract jobId from the URL
 * 3) call JobsDB same-origin APIs from the browser session (bypasses Cloudflare)
 * 4) fall back to drawer DOM / JSON-LD / title parsing
 */
(async function () {
  function textOf(el) {
    return ((el && (el.innerText || el.textContent)) || "").replace(/\s+/g, " ").trim();
  }

  function firstText(selectors, root) {
    const scope = root || document;
    for (const selector of selectors) {
      const el = scope.querySelector(selector);
      const value = textOf(el);
      if (value) return value;
    }
    return "";
  }

  function detectPlatform(url) {
    const host = (url || window.location.hostname || "").toLowerCase();
    if (host.includes("jobsdb.com")) return "JobsDB";
    if (host.includes("linkedin.com")) return "LinkedIn";
    if (host.includes("indeed.com")) return "Indeed";
    if (host.includes("ctgoodjobs")) return "CTGoodJobs";
    if (/(greenhouse|lever\.co|workday|ashbyhq|bamboohr)/i.test(host)) return "Company Website";
    return "Other";
  }

  function findDrawerRoot() {
    const candidates = [
      '[data-automation="jobAdDetails"]',
      '[data-automation="jobDetailsPage"]',
      '[data-automation="splitViewJobDetails"]',
      '[data-testid="job-details"]',
      '[data-testid="jobdetails"]',
      "aside[aria-modal='true']",
      "[role='dialog']",
      "[role='complementary']",
      "article[data-automation]",
    ];

    for (const selector of candidates) {
      const nodes = Array.from(document.querySelectorAll(selector));
      const visible = nodes.find((node) => {
        const style = window.getComputedStyle(node);
        const rect = node.getBoundingClientRect();
        return (
          style.display !== "none" &&
          style.visibility !== "hidden" &&
          rect.width > 180 &&
          rect.height > 180
        );
      });
      if (visible) return visible;
    }

    const panels = Array.from(
      document.querySelectorAll(
        "aside, [class*='drawer'], [class*='Drawer'], [class*='detail'], [class*='Detail'], [class*='split']"
      )
    );
    return (
      panels
        .filter((node) => {
          const rect = node.getBoundingClientRect();
          return rect.width > 280 && rect.height > 280 && rect.right > window.innerWidth * 0.35;
        })
        .sort((a, b) => b.getBoundingClientRect().height - a.getBoundingClientRect().height)[0] ||
      null
    );
  }

  function cleanTitle(raw) {
    return (raw || "")
      .replace(/\s*\|\s*JobsDB.*$/i, "")
      .replace(/\s*-\s*JobsDB.*$/i, "")
      .replace(/\s*\|\s*SEEK.*$/i, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function extractFromTitle(docTitle) {
    const cleaned = cleanTitle(docTitle);
    const parts = cleaned
      .split(/\s*[|\-–—]\s*/)
      .map((p) => p.trim())
      .filter(Boolean)
      .filter((p) => !/^(jobsdb|seek|linkedin|indeed)$/i.test(p));
    if (parts.length >= 2) {
      return { title: parts[0], company: parts[parts.length - 1] };
    }
    return { title: cleaned, company: "" };
  }

  function extractJobId() {
    const hrefs = [
      window.location.href,
      document.querySelector("link[rel='canonical']")?.href,
      ...Array.from(document.querySelectorAll("a[href*='/job/'], a[href*='jobId=']")).map((a) => a.href),
    ].filter(Boolean);

    for (const href of hrefs) {
      try {
        const url = new URL(href, window.location.origin);
        const fromQuery = url.searchParams.get("jobId") || url.searchParams.get("jobid");
        if (fromQuery) return fromQuery;
        const fromPath = (url.pathname.match(/\/job\/([^/?#]+)/i) || [])[1];
        if (fromPath) return fromPath;
      } catch (_) {}
    }
    return "";
  }

  function extractJobUrl(jobId) {
    if (jobId && /jobsdb\.com|seek\./i.test(window.location.hostname)) {
      return `${window.location.origin}/job/${jobId}`;
    }
    return (
      document.querySelector("link[rel='canonical']")?.href ||
      document.querySelector("a[href*='/job/']")?.href ||
      window.location.href
    );
  }

  function extractFromJsonLd() {
    const scripts = Array.from(document.querySelectorAll('script[type="application/ld+json"]'));
    for (const script of scripts) {
      try {
        const data = JSON.parse(script.textContent || "null");
        const items = Array.isArray(data) ? data : [data];
        for (const item of items) {
          const graph = item?.["@graph"] || [item];
          for (const node of graph) {
            if (!node) continue;
            const type = String(node["@type"] || "");
            if (/JobPosting/i.test(type)) {
              return {
                title: node.title || "",
                company: node.hiringOrganization?.name || "",
                description: typeof node.description === "string" ? node.description : "",
              };
            }
          }
        }
      } catch (_) {}
    }
    return null;
  }

  function extractFromDrawerText(root) {
    if (!root) return { title: "", company: "" };
    const lines = (root.innerText || "")
      .split("\n")
      .map((line) => line.replace(/\s+/g, " ").trim())
      .filter(Boolean)
      .filter((line) => line.length > 1 && line.length < 120)
      .filter(
        (line) =>
          !/^(save|share|apply|report|easy apply|quick apply|posted|views?|ago|full.?time|part.?time|contract|permanent)$/i.test(
            line
          )
      );

    return {
      title: lines[0] || "",
      company: lines[1] || "",
    };
  }

  async function fetchJobsDbDetails(jobId) {
    if (!jobId || !/jobsdb\.com/i.test(window.location.hostname)) return null;

    const endpoints = [
      `/apis/jobs-api/1/public/jobs/${encodeURIComponent(jobId)}`,
      `/job/api/jobsearch/chalice/jobdetails/jobid/${encodeURIComponent(jobId)}?siteKey=HK-Main&locale=en-HK`,
      `/api/jobdetails/jobid/${encodeURIComponent(jobId)}`,
    ];

    for (const endpoint of endpoints) {
      try {
        const response = await fetch(endpoint, {
          credentials: "include",
          headers: { Accept: "application/json" },
        });
        if (!response.ok) continue;
        const data = await response.json();
        const job = data?.job || data?.data || data?.jobDetails || data;
        const title =
          job?.title ||
          job?.jobTitle ||
          job?.advertisement?.title ||
          "";
        const company =
          job?.companyName ||
          job?.company?.name ||
          job?.advertiser?.name ||
          job?.advertisement?.advertiser?.name ||
          job?.hiringOrganization?.name ||
          "";
        const description =
          job?.jobDetail?.jobDescription?.text ||
          job?.description ||
          job?.advertisement?.description ||
          "";
        if (title || company) {
          return {
            title: cleanTitle(title),
            company: (company || "").trim(),
            description: typeof description === "string" ? description : "",
          };
        }
      } catch (_) {}
    }
    return null;
  }

  const banner = document.createElement("div");
  banner.id = "cv-tracer-banner";
  banner.textContent = "CV Tracer: capturing job details...";
  banner.style.cssText =
    "position:fixed;top:0;left:0;right:0;background:#49278d;color:#f5f2ff;padding:12px;text-align:center;z-index:2147483647;font:14px/1.4 sans-serif;box-shadow:0 2px 8px rgba(0,0,0,.35)";
  document.body.appendChild(banner);

  try {
    const drawer = findDrawerRoot();
    const scope = drawer || document;
    const jobId = extractJobId();
    const jobUrl = extractJobUrl(jobId);
    const platform = detectPlatform(jobUrl);

    let title = firstText(
      [
        '[data-automation="job-detail-title"]',
        '[data-automation="jobTitle"]',
        '[data-automation="jobAdTitle"]',
        '[data-testid="job-title"]',
        "h1",
      ],
      scope
    );
    let company = firstText(
      [
        '[data-automation="advertiser-name"]',
        '[data-automation="jobCompany"]',
        '[data-automation="job-detail-company"]',
        '[data-automation="jobCardCompanyLink"]',
        '[data-testid="advertiser-name"]',
        "a[href*='/companies/']",
        "a[href*='/company/']",
      ],
      scope
    );

    const apiDetails = await fetchJobsDbDetails(jobId);
    if (apiDetails) {
      title = apiDetails.title || title;
      company = apiDetails.company || company;
    }

    if (!title || !company) {
      const drawerGuess = extractFromDrawerText(drawer);
      title = title || drawerGuess.title;
      company = company || drawerGuess.company;
    }

    if (!title || !company) {
      const jsonLd = extractFromJsonLd();
      if (jsonLd) {
        title = title || jsonLd.title;
        company = company || jsonLd.company;
      }
    }

    if (!title || !company) {
      const fromOg = extractFromTitle(
        document.querySelector('meta[property="og:title"]')?.content || ""
      );
      title = title || fromOg.title;
      company = company || fromOg.company;
    }

    if (!title || !company) {
      const fromDoc = extractFromTitle(document.title);
      title = title || fromDoc.title || document.title;
      company = company || fromDoc.company;
    }

    const selection = window.getSelection().toString();
    const textSource = drawer || document.body;
    let text = selection.length > 50 ? selection : textOf(textSource);
    if (apiDetails?.description && apiDetails.description.length > 80) {
      text = apiDetails.description;
    }

    banner.textContent = "CV Tracer: generating tailored CV...";

    const response = await fetch("http://127.0.0.1:8000/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: cleanTitle(title) || document.title,
        company: company || null,
        url: jobUrl,
        text,
        platform,
      }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Request failed");

    banner.textContent = "CV Tracer: CV saved and job tracked. Open /tracker to review.";
    banner.style.background = "#15803D";
    setTimeout(() => banner.remove(), 5000);
  } catch (e) {
    banner.textContent = "CV Tracer error: " + e.message;
    banner.style.background = "#B91C1C";
    setTimeout(() => banner.remove(), 5000);
  }
})();
