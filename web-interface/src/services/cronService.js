// Cron Management Service for Web UI
const API_BASE = import.meta.env.VITE_SCRAPER_API || 'http://localhost:8000';

class CronService {
  constructor() {
    this.status = null;
    this.lastUpdate = null;
  }

  async startSchedule(cronExpression = '0 */2 * * *') {
    try {
      const response = await fetch(`${API_BASE}/cron/start`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ cron: cronExpression })
      });

      if (!response.ok) {
        throw new Error('Failed to start cron schedule');
      }

      const result = await response.json();
      await this.updateStatus();
      return result;
    } catch (error) {
      console.error('Failed to start cron:', error);
      throw error;
    }
  }

  async stopSchedule() {
    try {
      const response = await fetch(`${API_BASE}/cron/stop`, {
        method: 'POST'
      });

      if (!response.ok) {
        throw new Error('Failed to stop cron schedule');
      }

      const result = await response.json();
      await this.updateStatus();
      return result;
    } catch (error) {
      console.error('Failed to stop cron:', error);
      throw error;
    }
  }

  async updateStatus() {
    try {
      const response = await fetch(`${API_BASE}/cron/status`);
      
      if (!response.ok) {
        throw new Error('Failed to get cron status');
      }

      this.status = await response.json();
      this.lastUpdate = new Date();
      return this.status;
    } catch (error) {
      console.error('Failed to get cron status:', error);
      throw error;
    }
  }

  async getScrapeStats() {
    try {
      const response = await fetch(`${API_BASE}/stats/scrape`);
      
      if (!response.ok) {
        throw new Error('Failed to get scrape stats');
      }

      return await response.json();
    } catch (error) {
      console.error('Failed to get scrape stats:', error);
      throw error;
    }
  }

  async getOfferStats() {
    try {
      const response = await fetch(`${API_BASE}/stats/offers`);
      
      if (!response.ok) {
        throw new Error('Failed to get offer stats');
      }

      return await response.json();
    } catch (error) {
      console.error('Failed to get offer stats:', error);
      throw error;
    }
  }

  async getDifferences() {
    try {
      const response = await fetch(`${API_BASE}/stats/differences`);
      
      if (!response.ok) {
        throw new Error('Failed to get differences');
      }

      return await response.json();
    } catch (error) {
      console.error('Failed to get differences:', error);
      throw error;
    }
  }

  // Common cron expressions
  static getCronPresets() {
    return [
      { label: 'A cada 30 minutos', value: '*/30 * * * *' },
      { label: 'A cada hora', value: '0 * * * *' },
      { label: 'A cada 2 horas', value: '0 */2 * * *' },
      { label: 'A cada 4 horas', value: '0 */4 * * *' },
      { label: 'A cada 6 horas', value: '0 */6 * * *' },
      { label: 'A cada 12 horas', value: '0 */12 * * *' },
      { label: 'Diariamente às 9h', value: '0 9 * * *' },
      { label: 'Diariamente às 18h', value: '0 18 * * *' },
      { label: 'Segunda a sexta às 9h', value: '0 9 * * 1-5' },
      { label: 'Apenas nos fins de semana', value: '0 9 * * 0,6' }
    ];
  }

  // Format cron expression to human readable
  static formatCronExpression(cronExpression) {
    const presets = this.getCronPresets();
    const preset = presets.find(p => p.value === cronExpression);
    return preset ? preset.label : cronExpression;
  }

  // Get next run time from cron status
  getNextRunTime() {
    if (!this.status || !this.status.jobs || this.status.jobs.length === 0) {
      return null;
    }

    const job = this.status.jobs[0];
    return job.next_run ? new Date(job.next_run) : null;
  }

  // Check if cron is running
  isRunning() {
    return this.status && this.status.running;
  }

  // Check if currently scraping
  isScraping() {
    return this.status && this.status.is_scraping;
  }

  // Get last scrape time
  getLastScrapeTime() {
    if (!this.status || !this.status.last_scrape) {
      return null;
    }

    return new Date(this.status.last_scrape);
  }
}

export default new CronService();

