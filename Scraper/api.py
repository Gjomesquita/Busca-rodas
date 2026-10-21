from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
import asyncio
import os
import json
from typing import List, Dict, Any
from datetime import datetime

from main import main as run_scrape
from notification_service import NotificationService
from difference_detector import DifferenceDetector

app = FastAPI(title="Vehicle Scraper API")

# Allow local web dev (explicit origins required when allow_credentials=True)
app.add_middleware(
	CORSMiddleware,
	allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
	allow_credentials=True,
	allow_methods=["*"],
	allow_headers=["*"],
)

BASE_DIR = os.path.dirname(__file__)
RESULTS_PATH = os.path.join(BASE_DIR, 'results', 'resultados.json')
PARAMETERS_PATH = os.path.join(BASE_DIR, 'config', 'parameters.json')
CRON_CONFIG_PATH = os.path.join(BASE_DIR, 'cron_config.json')

# Initialize services
notification_service = NotificationService()
difference_detector = DifferenceDetector()
scheduler = AsyncIOScheduler()

# Global state
is_scraping = False
last_scrape_time = None


@app.get("/health")
def health() -> Dict[str, str]:
	return {"status": "ok"}


async def _run_scrape_job() -> None:
	global is_scraping, last_scrape_time
	
	if is_scraping:
		print("Scrape job already running, skipping...")
		return
	
	is_scraping = True
	last_scrape_time = datetime.now()
	
	try:
		print(f"Starting scheduled scrape at {last_scrape_time}")
		
		# Load current results for comparison
		current_results = []
		if os.path.exists(RESULTS_PATH):
			with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
				current_results = json.load(f)
		
		# Run the scrape
		await run_scrape()
		
		# Load new results
		new_results = []
		if os.path.exists(RESULTS_PATH):
			with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
				new_results = json.load(f)
		
		# Detect new offers
		new_offers = difference_detector.detect_new_offers(new_results)
		
		if new_offers:
			print(f"Found {len(new_offers)} new offers, sending notifications...")
			notification_service.send_new_offers_notification(new_offers)
		else:
			print("No new offers found")
			
	except Exception as error:
		print(f"Scheduled scrape job failed: {error}")
	finally:
		is_scraping = False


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


# Notification endpoints
@app.post("/notifications/subscribe")
async def subscribe_notifications(subscription: Dict[str, Any]):
	"""Subscribe to push notifications"""
	success = notification_service.add_subscription(subscription)
	if success:
		return {"status": "subscribed"}
	else:
		raise HTTPException(status_code=500, detail="Failed to subscribe")


@app.delete("/notifications/unsubscribe")
async def unsubscribe_notifications(endpoint: str):
	"""Unsubscribe from push notifications"""
	success = notification_service.remove_subscription(endpoint)
	if success:
		return {"status": "unsubscribed"}
	else:
		raise HTTPException(status_code=500, detail="Failed to unsubscribe")


@app.get("/notifications/subscriptions")
async def get_subscriptions():
	"""Get current notification subscriptions"""
	return {"subscriptions": notification_service.subscriptions}


@app.post("/notifications/test")
async def test_notifications():
	"""Send a real Web Push test notification to all subscriptions"""
	try:
		summary = notification_service.send_notification(
			title="🔔 Teste de Notificação",
			body="Esta é uma notificação de teste real do Buscador de Veículos",
			data={"type": "test"}
		)
		return {"status": "ok", **summary}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


# Cron scheduling endpoints
def _load_cron_config() -> Dict[str, Any]:
	"""Load persisted cron configuration (survives container restarts)"""
	try:
		if os.path.exists(CRON_CONFIG_PATH):
			with open(CRON_CONFIG_PATH, 'r', encoding='utf-8') as f:
				return json.load(f)
	except Exception as error:
		print(f"Error loading cron config: {error}")
	return {}


def _save_cron_config(cron_expression: str) -> None:
	"""Persist cron configuration to disk"""
	try:
		with open(CRON_CONFIG_PATH, 'w', encoding='utf-8') as f:
			json.dump({"enabled": True, "cron": cron_expression}, f, ensure_ascii=False, indent=2)
	except Exception as error:
		print(f"Error saving cron config: {error}")


def _start_scheduler(cron_expression: str) -> None:
	"""(Re)configure the scheduler with the given cron expression and start it"""
	if scheduler.running:
		scheduler.shutdown()

	scheduler.configure(timezone='America/Sao_Paulo')
	scheduler.add_job(
		_run_scrape_job,
		CronTrigger.from_crontab(cron_expression),
		id='scrape_job',
		name='Automatic Vehicle Scraping',
		replace_existing=True
	)
	scheduler.start()


@app.post("/cron/start")
async def start_cron_schedule(schedule: Dict[str, Any]):
	"""Start cron scheduling for automatic scraping"""
	try:
		# Configure new scheduler
		cron_expression = schedule.get('cron', '0 */2 * * *')  # Default: every 2 hours
		_start_scheduler(cron_expression)

		# Persist so the schedule is restored automatically after a restart
		_save_cron_config(cron_expression)
		print(f"Cron schedule started ({cron_expression}) and persisted to cron_config.json")

		return {"status": "started", "schedule": cron_expression}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.post("/cron/stop")
async def stop_cron_schedule():
	"""Stop cron scheduling"""
	try:
		if scheduler.running:
			scheduler.shutdown()

		# Remove persisted config so a restart does not re-schedule
		if os.path.exists(CRON_CONFIG_PATH):
			os.remove(CRON_CONFIG_PATH)
		print("Cron schedule stopped and cron_config.json removed")

		return {"status": "stopped"}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.get("/cron/status")
async def get_cron_status():
	"""Get cron scheduling status"""
	jobs = []
	if scheduler.running:
		jobs = [{"id": job.id, "name": job.name, "next_run": str(job.next_run_time)} for job in scheduler.get_jobs()]
	
	return {
		"running": scheduler.running,
		"jobs": jobs,
		"is_scraping": is_scraping,
		"last_scrape": last_scrape_time.isoformat() if last_scrape_time else None
	}


# Statistics endpoints
@app.get("/stats/scrape")
async def get_scrape_stats():
	"""Get scraping statistics"""
	return difference_detector.get_scrape_stats()


@app.get("/stats/offers")
async def get_offer_stats():
	"""Get current offer statistics"""
	try:
		if not os.path.exists(RESULTS_PATH):
			return {"error": "No results found"}
		
		with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
			offers = json.load(f)
		
		return difference_detector.get_offer_statistics(offers)
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.get("/stats/differences")
async def get_differences():
	"""Get information about new offers since last scrape"""
	try:
		if not os.path.exists(RESULTS_PATH):
			return {"new_offers": [], "stats": {}}
		
		with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
			current_offers = json.load(f)
		
		# Read-only detection: does not consume/update the scrape history
		new_offers = difference_detector.detect_new_offers(current_offers, update_history=False)
		
		return {
			"new_offers": new_offers,
			"new_count": len(new_offers),
			"total_count": len(current_offers),
			"stats": difference_detector.get_scrape_stats()
		}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


# Startup event
@app.on_event("startup")
async def startup_event():
	"""Initialize services on startup"""
	print("Starting Vehicle Scraper API...")
	print("Notification service initialized")
	print("Difference detector initialized")
	print("Scheduler initialized")

	# Restore persisted cron schedule after a container restart
	cron_config = _load_cron_config()
	if cron_config.get('enabled'):
		try:
			cron_expression = cron_config.get('cron', '0 */2 * * *')
			_start_scheduler(cron_expression)
			print(f"Cron schedule restored from cron_config.json ({cron_expression})")
		except Exception as error:
			print(f"Failed to restore cron schedule: {error}")


# Shutdown event
@app.on_event("shutdown")
async def shutdown_event():
	"""Cleanup on shutdown"""
	print("Shutting down Vehicle Scraper API...")
	if scheduler.running:
		scheduler.shutdown()
	print("Scheduler stopped")
