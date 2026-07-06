# Deploying DIOS to Google Cloud

Everything below uses your project. The app code does **not** change — moving to
GCP is enabling services, setting credentials, and flipping `DIOS_ENV=gcp`.

```bash
# fill these once
export PROJECT_ID=project-04d31708-42b3-4b32-9f0   # verify: gcloud config get-value project
export REGION=asia-south1                          # Mumbai — supports Cloud Run L4 GPUs
export BUCKET=${PROJECT_ID}-dios
export SA=dios-sa@${PROJECT_ID}.iam.gserviceaccount.com
gcloud config set project $PROJECT_ID
```

## 1. Enable the APIs

```bash
gcloud services enable bigquery.googleapis.com storage.googleapis.com \
  firestore.googleapis.com aiplatform.googleapis.com run.googleapis.com \
  cloudbuild.googleapis.com artifactregistry.googleapis.com
```

## 2. Create the three data resources

```bash
gcloud storage buckets create gs://$BUCKET --location=$REGION
bq --location=$REGION mk --dataset ${PROJECT_ID}:dios
gcloud firestore databases create --location=$REGION      # Native mode
```

## 3. Service account for the deployed app

```bash
gcloud iam service-accounts create dios-sa --display-name "DIOS runtime"
for ROLE in bigquery.dataEditor bigquery.jobUser storage.objectAdmin \
            datastore.user aiplatform.user; do
  gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:$SA" --role="roles/$ROLE"
done
```

For running from your **laptop** against the cloud first (recommended sanity
check before deploying): `gcloud auth application-default login`, then set the
`.env` below and run `uvicorn app.main:app` locally — it will hit BigQuery,
Cloud Storage, Firestore, and Vertex.

## 4. Backend config (`backend/.env`)

```
DIOS_ENV=gcp
DIOS_LLM_PROVIDER=vertex
DIOS_GCP_PROJECT=project-04d31708-42b3-4b32-9f0
DIOS_GCS_BUCKET=project-04d31708-42b3-4b32-9f0-dios
DIOS_BQ_DATASET=dios
DIOS_BQ_LOCATION=asia-south1
DIOS_VERTEX_LOCATION=asia-south1
DIOS_LLM_MODEL=gemini-2.5-flash
```

(You can keep `DIOS_LLM_PROVIDER=gemini` + `DIOS_GEMINI_API_KEY=...` instead of
Vertex — the LLM choice is independent of the infra.)

## 5. Deploy backend → Cloud Run

Cloud Build builds the image (no local Docker needed):

```bash
gcloud run deploy dios-api --source backend --region $REGION \
  --service-account $SA --allow-unauthenticated \
  --set-env-vars DIOS_ENV=gcp,DIOS_LLM_PROVIDER=vertex,\
DIOS_GCP_PROJECT=$PROJECT_ID,DIOS_GCS_BUCKET=$BUCKET,DIOS_BQ_DATASET=dios,\
DIOS_BQ_LOCATION=$REGION,DIOS_VERTEX_LOCATION=$REGION,DIOS_LLM_MODEL=gemini-2.5-flash
```

Note the URL it prints (e.g. `https://dios-api-xxxx.$REGION.run.app`).

## 6. Deploy frontend → Cloud Run

The frontend proxies `/api/*` to the backend, so point it at the URL above:

```bash
gcloud run deploy dios-web --source frontend --region $REGION \
  --allow-unauthenticated \
  --set-env-vars DIOS_API_URL=https://dios-api-xxxx.$REGION.run.app
```

Open the `dios-web` URL — that's your live app.

## 7. NVIDIA acceleration (the headline)

Run the ingestion/profiling benchmark on an L4 GPU to get CPU-vs-GPU evidence.
The fastest path for a demo is a Cloud Run **job** with a GPU:

```bash
gcloud run jobs deploy dios-benchmark --source backend --region $REGION \
  --gpu 1 --gpu-type nvidia-l4 --cpu 4 --memory 16Gi \
  --command python --args -m,cudf.pandas,benchmark.py,/data/311.csv
gcloud run jobs execute dios-benchmark --region $REGION
```

Compare against the CPU run (`python benchmark.py 311.csv`). L4 needs ≥4 CPU and
≥16 GiB; drivers are pre-installed. (A Colab GPU notebook running the same two
commands is an even quicker way to produce the timing chart.)

## Cost note

You're on trial credits (~₹28,710). Everything here fits the free/credit tier
for a hackathon. Set a **budget alert** (Billing → Budgets & alerts) at, say,
₹5,000 so nothing runs away. Cloud Run scales to zero when idle, so the app
costs nothing between demos.
