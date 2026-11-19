# Finance training workspace

The active Finance workspace contains the twenty claims in `maintenance_data.TRAIN_IDS`, from the pinned source pack and recorded v3 extracted inputs. Original PDFs remain attached. Existing review decisions are preserved.

The Finance and Excel export tutorials have been removed. The eight additional `C-DEMO-*` samples are archived out of the queue and payment views. Their source records remain recoverable from the database and the backup under `poc/output/training-demo/backups/`.

The active database is `poc/output/training-demo/poc.sqlite`. Live intake remains off. The ten testing claims are reserved for the separate Google Drive / Gmail intake demonstration.

Run from `Workflow-part`:

```sh
python -m poc.wayfarer_poc --port 8880 --state poc/output/training-demo/poc.sqlite --accounts-state poc/output/application/poc.sqlite --demo-login
```

The host-only `seed_training_claims(app)` initializes an empty queue; it does not reset the workspace on restart.

Checks:

```sh
python -m unittest eval.tests.test_finance_training_demo eval.tests.test_settlements
npm --prefix poc/wayfarer_ui run poc:build
npm --prefix poc/wayfarer_ui run test:payments
node poc/wayfarer_ui/tests/approve-next-check.mjs
```
