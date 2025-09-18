from fastapi import FastAPI, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import os
import json
from typing import List, Dict, Any

from main import main as run_scrape

app = FastAPI(title="Vehicle Scraper API")

# Allow local web dev
app.add_middleware(
	CORSMiddleware,
	allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
	allow_credentials=True,
	allow_methods=["*"],
	allow_headers=["*"],
)

RESULTS_PATH = os.path.join(os.path.dirname(__file__), 'results', 'resultados.json')


@app.get("/health")
def health() -> Dict[str, str]:
	return {"status": "ok"}


async def _run_scrape_job() -> None:
	try:
		await run_scrape()
	except Exception as error:
		print(f"Scrape job failed: {error}")


@app.post("/scrape")
async def trigger_scrape(background_tasks: BackgroundTasks) -> Dict[str, str]:
	# Run the scraper in the background so the request returns immediately
	background_tasks.add_task(_run_scrape_job)
	return {"status": "started"}


@app.get("/results")
async def get_results():
	if not os.path.exists(RESULTS_PATH):
		return JSONResponse(content=[], media_type="application/json")
	try:
		with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
			data: List[Dict[str, Any]] = json.load(f)
		return JSONResponse(content=data, media_type="application/json")
	except Exception as error:
		return JSONResponse(status_code=500, content={"error": str(error)})
