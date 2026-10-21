package com.buscador.veiculos.domain.usecase

import com.buscador.veiculos.data.repository.VehicleRepository
import com.buscador.veiculos.data.remote.ScrapingService
import com.buscador.veiculos.data.remote.SitePatternManager
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.first
import javax.inject.Inject

class ScrapeVehiclesUseCase @Inject constructor(
    private val scrapingService: ScrapingService,
    private val vehicleRepository: VehicleRepository,
    private val patternManager: SitePatternManager
) {
    suspend operator fun invoke(): Result<List<com.buscador.veiculos.domain.model.Vehicle>> {
        return try {
            val parameters = vehicleRepository.getAllSearchParameters().first()
            val allSites = patternManager.getAllSites()
            
            println("DEBUG: Found ${parameters.size} parameters")
            println("DEBUG: Found ${allSites.size} sites: $allSites")
            
            // Clear previous results
            vehicleRepository.clearAllVehicles()
            
            // Concurrent scraping using coroutines
            val results = coroutineScope {
                allSites.map { siteName ->
                    async {
                        println("DEBUG: Scraping site: $siteName")
                        scrapingService.scrapeSite(siteName, parameters)
                    }
                }.map { it.await() }.flatten()
            }
            
            println("DEBUG: Total results found: ${results.size}")
            vehicleRepository.saveVehicles(results)
            Result.success(results)
        } catch (e: Exception) {
            println("DEBUG: Error in ScrapeVehiclesUseCase: ${e.message}")
            e.printStackTrace()
            Result.failure(e)
        }
    }
}
