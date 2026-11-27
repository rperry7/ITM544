# Cost Report — Complete After Deployment

**Project budget target:** under $2.00 total. Instructor's estimate of the Lab 06 stack is roughly $0.07/hour (about 28.6 hours for $2 if there were no other charges). **This is an estimate, not a price quotation.** The final project adds private S3 artifact storage and AWS SES verification emails; fees and free tiers depend on actual account state and region.

After the project, paste actual output of `python budget.py` here. Include run start/end timestamps and state whether any session was left running overnight.

- Total active AWS stack hours: **pending**
- Estimated infrastructure cost from project rate: **pending**
- Gemini daily calls (from DynamoDB before deletion): **pending**
- SES emails accepted by service: **pending**
- AWS Billing verified total for this workload: **pending**
- Number of create/delete sessions: **pending**
- Difference between estimate and actual charges: **pending**
- Cleanup verification: **pending**

Note: `budget_sessions.json` tracks wall-clock runtime from create and delete wrappers; it does **not** replace AWS billing metrics and cannot count costs from resources left behind by failed deployments outside the project. The Python teardown should run whether the live demo succeeds or fails.
