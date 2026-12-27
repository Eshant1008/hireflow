import { test, expect } from "@playwright/test";

test("Complete 24-step recruiter workflow E2E (isolated synthetic data)", async ({ page }) => {
  const consoleErrors: string[] = [];
  const failedRequests: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const txt = msg.text();
      // Expected Chromium log when probing uncreated /plan or /report before generation
      if (txt.includes("status of 404 (Not Found)")) return;
      consoleErrors.push(txt);
    }
  });
  page.on("response", (res) => {
    const status = res.status();
    const url = res.url();
    // Ignore expected 404 when checking for an uncreated plan/report
    if (status >= 400 && !(status === 404 && (url.includes("/plan") || url.includes("/report")))) {
      failedRequests.push(`${status} ${url}`);
    }
  });

  // 1. Open HireFlow
  await page.goto("/");
  await expect(page.getByText("Create Administrator Account")).toBeVisible();

  // 2. Bootstrap initial administrator (isolated E2E DB)
  await page.getByPlaceholder("Jane Recruiter").fill("E2E Admin");
  await page.getByPlaceholder("recruiter@company.com").fill("admin@e2e.example");
  await page.getByPlaceholder("Minimum 8 characters").fill("E2eAdminPass123!");
  await page.getByRole("button", { name: "Create Admin & Enter Workspace" }).click();

  // 3. Signed in and workspace visible
  await expect(page.getByText("HireFlow Intelligence Workspace")).toBeVisible();
  await expect(page.getByText("E2E Admin")).toBeVisible();

  // 4-6. Create ML Engineer job, submit JD, extract requirements
  await page.getByRole("button", { name: "Load Sample ML Engineer JD" }).click();
  await page.getByRole("button", { name: "Analyze Job with AI Agent" }).click();
  await expect(page.getByText("Analysis Complete (4 Requirements)")).toBeVisible();
  await expect(page.getByRole("heading", { name: "AWS" })).toBeVisible();

  // 7. Upload THREE synthetic distinct resumes
  await page.getByRole("tab", { name: "2. Candidate Profiles" }).click();
  const fileInput = page.locator('input[type="file"]');
  await fileInput.setInputFiles([
    {
      name: "alex_rivera.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Alex Rivera\n5 years Python and FastAPI inference APIs.\nSkills: AWS, Docker"),
    },
    {
      name: "samira_khan.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Samira Khan\nTrained ML models in Python.\nSkills: Python, PyTorch"),
    },
    {
      name: "devon_brooks.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Devon Brooks\nSQL reporting experience.\nSkills: SQL"),
    },
  ]);
  await page.getByRole("button", { name: "Process Uploaded Resumes" }).click();
  await expect(page.getByRole("heading", { name: "Alex Rivera" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Samira Khan" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Devon Brooks" })).toBeVisible();

  // 8. Inspect extracted candidate evidence for Alex Rivera
  const alexRow = page.getByRole("heading", { name: "Alex Rivera" }).locator("xpath=ancestor::div[contains(@class,'border-slate-200')][1]");
  await alexRow.getByRole("button", { name: "Inspect Candidate Intelligence" }).click();
  await page.getByRole("button", { name: /Evidence Provenance Inspector/ }).click();
  await expect(page.getByText(/5 years Python and FastAPI inference APIs/i).first()).toBeVisible();
  await page.getByRole("button", { name: "✕" }).click();

  // 9. Run requirement-to-evidence mapping for Alex Rivera
  await page.locator("#active-cand-select").selectOption({ label: "Alex Rivera" });
  await page.getByRole("tab", { name: "3. Requirement Matrix" }).click();
  await page.getByRole("button", { name: "Run AI Requirement Mapping" }).click();
  await expect(page.getByText("Resume: Needs Validation").first()).toBeVisible();

  // 10. Verify Candidate Grouping (4 cohorts visible)
  await page.getByRole("tab", { name: "4. Groups & Coverage" }).click();
  await expect(page.getByText("Evidence-Based Candidate Groups")).toBeVisible();
  await expect(page.getByRole("button", { name: /Needs Validation/ })).toBeVisible();
  await expect(page.getByRole("cell", { name: /Alex Rivera/ })).toBeVisible();

  // 11-12. Open Interview Workspace & generate personalized plan
  await page.getByRole("tab", { name: "5. Interview Workspace" }).click();
  await page.getByRole("button", { name: "Generate Interview Plan" }).click();
  await expect(page.getByText(/Plan Active/)).toBeVisible();

  // 13-14. Switch to Live Workspace, submit vague AWS answer, verify adaptive follow-up
  await page.getByRole("button", { name: /Live Interview Workspace/ }).click();
  await page.locator("button").filter({ hasText: /AWS/i }).first().click();
  const textarea = page.locator("textarea");
  await textarea.fill("Yes I used AWS a bit.");
  await page.getByRole("button", { name: "Analyze Answer with AI" }).click();
  await expect(page.getByText(/Follow-up #1/)).toBeVisible();

  // 15-16. Submit detailed answer on follow-up, verify validation update
  await textarea.fill("I deployed our FastAPI service on AWS EC2 behind an Application Load Balancer with Auto Scaling Groups.");
  await page.getByRole("button", { name: "Analyze Answer with AI" }).click();
  await expect(page.getByText("sufficient", { exact: true })).toBeVisible();

  // 17-19. Generate report v1, add note, set decision, regenerate v2, verify preserved
  await page.getByRole("tab", { name: "6. Evaluation Report" }).click();
  await page.getByRole("button", { name: "Generate Standardized Report" }).first().click();
  await expect(page.getByText("Version 1 Active")).toBeVisible();

  await page.getByPlaceholder("Add recruiter observation note...").fill("Verified AWS ownership clearly.");
  await page.getByRole("button", { name: "Add Note" }).click();
  await expect(page.getByText("Verified AWS ownership clearly.")).toBeVisible();

  await page.getByRole("button", { name: "Request Additional Validation" }).click();
  await expect(page.getByText("REQUEST_ADDITIONAL_VALIDATION")).toBeVisible();

  await page.getByRole("button", { name: "Regenerate Report" }).click();
  await expect(page.getByText("Version 2 Active")).toBeVisible();
  await expect(page.getByText("Verified AWS ownership clearly.")).toBeVisible();
  await expect(page.getByText("REQUEST_ADDITIONAL_VALIDATION")).toBeVisible();

  // 20. Search for candidates with validated AWS evidence
  await page.getByRole("tab", { name: "7. Candidate Search" }).click();
  await page.getByPlaceholder(/Find candidates with Python/i).fill("Candidates with validated AWS experience");
  await page.getByRole("button", { name: /Search Candidate Pool/ }).click();
  await expect(page.getByRole("heading", { name: "Alex Rivera" })).toBeVisible();
  await expect(page.getByText(/structured_deterministic/)).toBeVisible();

  // 21. Inspect Evidence Graph
  await page.getByRole("tab", { name: "8. Evidence Graph" }).click();
  await expect(page.getByRole("heading", { name: /Evidence Graph & Traceability: Alex Rivera/ })).toBeVisible();
  await expect(page.getByText(/VALIDATED/i).first()).toBeVisible();

  // 22. Inspect Audit Trail
  await page.getByRole("tab", { name: "9. Audit Trail" }).click();
  await expect(page.getByText(/INTERVIEW REPORT REGENERATED/i).first()).toBeVisible();

  // 23-24. Log out & verify protected access returns to Sign In
  await page.getByRole("button", { name: "Sign Out" }).click();
  await expect(page.getByText("Sign in to HireFlow")).toBeVisible();

  expect(consoleErrors, `Console errors: ${consoleErrors.join("; ")}`).toEqual([]);
  expect(failedRequests, `Failed HTTP requests: ${failedRequests.join("; ")}`).toEqual([]);
});
