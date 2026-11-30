from fastapi import FastAPI, BackgroundTasks, HTTPException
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
	allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "http://127.0.0.1:5173", "*"],
	allow_credentials=True,
	allow_methods=["*"],
	allow_headers=["*"],
)

BASE_DIR = os.path.dirname(__file__)
RESULTS_PATH = os.path.join(BASE_DIR, 'results', 'resultados.json')
PARAMETERS_PATH = os.path.join(BASE_DIR, 'config', 'parameters.json')


@app.get("/health")
def health() -> Dict[str, str]:
	return {"status": "ok"}


async def _run_scrape_job() -> None:
	try:
		await run_scrape()
	except Exception as error:
		print(f"Scrape job failed: {error}")


@app.post("/scrape")
async def trigger_scrape() -> Dict[str, str]:
	await _run_scrape_job()
	return {"status": "finished"}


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


@app.get("/parameters")
async def get_parameters():
	try:
		with open(PARAMETERS_PATH, 'r', encoding='utf-8') as f:
			data = json.load(f)
		return JSONResponse(content=data, media_type="application/json")
	except FileNotFoundError:
		raise HTTPException(status_code=404, detail="parameters.json not found")
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.put("/parameters")
async def put_parameters(payload: List[Dict[str, Any]]):
	try:
		os.makedirs(os.path.dirname(PARAMETERS_PATH), exist_ok=True)
		with open(PARAMETERS_PATH, 'w', encoding='utf-8') as f:
			json.dump(payload, f, ensure_ascii=False, indent=2)
		return {"status": "saved"}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))
