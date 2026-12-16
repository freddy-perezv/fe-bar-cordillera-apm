# QA bank - Cordillera APM

Answers are short and grounded in the evidence. Synthetic data, fictional customer. Any USD number is **simulated, to be validated in pilot with customer baseline**.

## A. Business and value

**1. What is the value in one sentence?**
Ranking the fleet by 72-hour failure risk lets planners turn some unplanned breakdowns into planned repairs. The reference simulation gives about USD 807k per month (simulated, to be validated in pilot with customer baseline), but the pilot has to measure it.

**2. What does the model actually catch?**
On held-out synthetic data, 64 % of failures get an alert at least 24 hours ahead (actionable recall), with a median lead time of 38.9 hours. Recall at 80 % precision is 0.47. Those are the honest numbers, not the 88 % event recall that includes late alerts.

**3. Why not just use the OEM service interval?**
We keep the OEM interval as the baseline. The product adds the condition signal on top. The What-if shows the OEM interval plus 70 % action beats the status quo; shortening the interval to 17 days loses money at 50 % action (about -USD 97k per month, simulated). More services are not free.

**4. Is this just a dashboard?**
No. It ranks trucks, explains each risk with the top three sensor drivers, records planner decisions in Lakebase, and simulates interventions. The dashboard is one of several surfaces on the same governed metrics.

**5. Who owns the decision?**
The Maintenance Superintendent and planners. The model is advisory; alerts recommend "schedule planned repair within 24 h" or "inspect at next shift change".

**6. What is the pilot cost to us?**
Six weeks with planners, a superintendent and a reliability engineer, plus access to historian and CMMS extracts. Platform cost is small compared with one avoided unplanned repair, but we will show the actual billing in the readout rather than an estimate.

**7. How do we know the USD number is not made up?**
Every cost input is in one file, `config/business_assumptions.yml`, with a comment saying it is an assumption. The simulator is tested against a reference table. The pilot replaces every assumption with the customer's cost data in week one.

**8. Why six weeks?**
Week 1 is baseline and assumptions, week 2 is back-test on customer history, weeks 3-4 are shadow and then live use at one pit, week 5 extends, week 6 is the readout. Success criteria are agreed up front.

**9. What if the customer's data is worse than the synthetic data?**
The quality gate blocks training on failed checks and the quarantine table shows what was rejected. We expect the back-test to be the first real test. We will report that honestly.

## B. Objections

**10. "We already have OEM telematics."**
Good. Telematics is a source, not a decision. The product uses the same kind of sensor signals and adds three things: a model trained for a 72-hour window, per-truck explanations, and a planner workflow with decisions stored for audit. We can ingest telematics as another bronze source; the silver contract stays the same.

**11. "False alarms will annoy planners."**
They will. At the operating point we see about 0.13 false alarm episodes per truck-week on test, and the threshold is set for 80 % precision. The pilot agrees a tolerance with the superintendent (proposed <= 0.15). Alerts are triaged, not auto-actioned, and every alert shows its drivers.

**12. "Sudden failures will still surprise us."**
Yes. About 12 % of failures in the simulation have no precursor, and the model cannot warn on them. That limits recall; PM and inspections still matter. We say this on the first slide.

**13. "Is the data real?"**
No. It is synthetic data for a fictional company, generated with a fixed seed so it can be reproduced. The pilot uses the customer's own historian and CMMS data.

**14. "Your model is a black box."**
It is a gradient-boosted tree model with exact TreeSHAP explanations. Each truck shows its top three signals with direction and units. We also keep a logistic regression baseline and only promote a model that beats it.

**15. "Can I trust the copilot's maintenance answers?"**
It answers only from the manuals, cites the section, and says "not found in manuals" otherwise. On 36 evaluation questions, 6 of 6 out-of-scope questions were declined and answerable questions scored groundedness 0.89 and correctness 0.94. It is an aid to the manual, not a replacement for it.

**16. "The Genie answers are not always right."**
Correct, 18 of 20 benchmark questions match. The two misses are documented: one predicate over-matches a status value, one time window is ambiguous. We fix these with governed instructions and metric definitions, and we re-run the benchmark in each job.

**17. "Why not a bigger model?"**
We tested a logistic regression baseline and LightGBM. LightGBM wins on recall at 80 % precision and on lead time. Bigger models would need more data than a six-week pilot provides; we would rather show a measured gain.

**18. "We do not have the staff to run this."**
The bundle deploys everything as code; the runbook covers schedules, alerts and playbooks. Operations needs a data engineer for pipeline issues and a reliability engineer for model review. Run cost and staffing are part of the pilot readout.

**19. "Why does the What-if number differ between the reference and the screen?"**
The reference uses default simulator inputs (event recall 0.60, false alarms 0.12). The page calibrates from the measured model (0.64, 0.13). We are aligning them before the readout. Both are labelled simulated.

## C. Security, data and governance

**20. "Is this secure?"**
Access is by Unity Catalog grants, row filters by pit, and a column mask on operator IDs. The app runs as its own service principal with least-privilege grants. Authentication is OAuth only. CMMS credentials live in a secret scope.

**21. "Can a planner see other pits?"**
Not if they are assigned to one pit: the row filter uses the planner-to-pit table. Note that the current filter default is open for principals in no group; we fix that before the pilot.

**22. "Who can see operator names?"**
Nobody. Operator IDs are pseudonymised in the data and masked for everyone except planners and engineers.

**23. "What about the 32 grants that show as not existing?"**
They are the four APM groups. Unity Catalog grants need account-level groups, which the customer's admin creates in week one. The job logs them as pending rather than hiding them.

**24. "How much does governance cost?"**
On run time, governance tasks and the quarantine flow are 15.6 % of the seconds in the last ten runs. Billing for that share is still populating. We will report the billed figure, not the proxy, in the readout.

**25. "Where does the data live?"**
In a Unity Catalog catalog with bronze, silver, gold, ml and ops schemas, in the customer's cloud storage. The landing area is a governed volume.

**26. "Is the model drifting?"**
We compute a monthly PSI on the risk score and key features. June 2026 (a partial month) showed moderate drift of 0.11. The months we have checked so far (July and August) are stable on the score; we have not reviewed every later month. A significant drift triggers a retraining review.

**27. "What happens if the model is wrong?"**
Alerts are advisory. A wrong alert costs an inspection; a missed alert means the current process. We can roll the serving endpoint back to the previous version in minutes, using the alias, and re-score.

## D. Technical

**28. "How is data leakage prevented?"**
Chronological split with a 73-hour gap (above the 72-hour label horizon), features that only look backwards, a forbidden-column check, a future-perturbation test, and a negative control that must fail. All six tests pass on the current model.

**29. "How long does a run take?"**
The full end-to-end job ran in 16.4 minutes in the evidence run; the governance child job 3.5 minutes. Pipeline is 1.9 minutes.

**30. "Why serverless?"**
No cluster management and pay-per-run. The pipeline, jobs and warehouse are serverless; the warehouse auto-stops after 10 minutes.

**31. "How fast is the app?"**
Warm API latency at p50 is under 0.8 s on the main pages, but the Truck Detail page p95 is 11.6 s against a 2 s target. We know this and it is in the performance evidence. The plan is to fix the query path before the pilot.

**32. "What if the pipeline fails?"**
The job alerts by email, the quality gate stops training on bad data, and the runbook covers rerun, repair and backfill. The pipeline does not full-refresh by default, because a bronze full refresh is expensive and changes downstream data.

**33. "Can we connect our CMMS?"**
The design is documented: Lakeflow Connect from SQL Server with change tracking, into bronze, with silver unchanged. It has not been executed because there is no customer CMMS in this build. Activation is pilot week 1 and needs network and credentials.

**34. "What data do you need from us?"**
Historian export (5-minute, per truck, with units), CMMS work orders with failure codes and PM due dates, asset list with pit assignment, cost assumptions, and the operator roster in pseudonymised form.

**35. "Why LightGBM and not deep learning?"**
Tabular features, few failure events (about 200 per six months), and a need for exact explanations. Tree models with TreeSHAP fit that; they also train in seconds and are easy to validate.

**36. "How do you test the model in production?"**
Shadow mode in pilot week 3 (scores visible, no action taken from them) and a champion-vs-challenger check on each run. Promotion needs to beat both the baseline and the current champion on the current test window.

**37. "What is the governance tax and why measure it?"**
The share of compute spent on quality, governance and monitoring. We measure it so the cost of control is visible, not hidden. Method and current value are in `governance.md` §9.

## E. Scope and next steps

**38. "What is in Part 1 and what is not?"**
In: ingest, quality, model, scoring, app, copilot, genie, governance, evidence. Not in: live CMMS connector, automatic work-order creation, and customer data. Those are documented next steps.

**39. "What would make you stop the pilot?"**
Actionable recall on the customer back-test below about 0.5, false alarms above what planners accept, or the baseline showing no reduction in unplanned hours. Those criteria are agreed in week one.

**40. "What do we get at the end of the pilot?"**
A measured back-test on our data, a live shadow log, planner time measurements, the governed KPI set, a runbook for operations, and a go/no-go with real numbers.
