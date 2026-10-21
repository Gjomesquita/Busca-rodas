package com.buscador.veiculos.data.repository

import com.buscador.veiculos.data.local.VehicleDao
import com.buscador.veiculos.data.local.SearchParameterDao
import com.buscador.veiculos.domain.model.SearchParameter
import com.buscador.veiculos.domain.model.Vehicle
import kotlinx.coroutines.flow.Flow
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class VehicleRepository @Inject constructor(
    private val vehicleDao: VehicleDao,
    private val searchParameterDao: SearchParameterDao
) {
    fun getAllVehicles(): Flow<List<Vehicle>> = vehicleDao.getAllVehicles()
    
    fun getVehiclesBySite(site: String): Flow<List<Vehicle>> = vehicleDao.getVehiclesBySite(site)
    
    fun searchVehicles(searchTerm: String): Flow<List<Vehicle>> = vehicleDao.searchVehicles(searchTerm)
    
    fun getVehiclesByPriceRange(minPrice: Double, maxPrice: Double): Flow<List<Vehicle>> = 
        vehicleDao.getVehiclesByPriceRange(minPrice, maxPrice)
    
    suspend fun saveVehicles(vehicles: List<Vehicle>) = vehicleDao.insertVehicles(vehicles)
    
    suspend fun clearAllVehicles() = vehicleDao.deleteAllVehicles()
    
    suspend fun getVehicleCount(): Int = vehicleDao.getVehicleCount()
    
    fun getAllSearchParameters(): Flow<List<SearchParameter>> = searchParameterDao.getAllParameters()
    
    suspend fun saveSearchParameter(parameter: SearchParameter) {
        try {
            println("DEBUG: Saving single parameter: ${parameter.modelo}")
            searchParameterDao.insertParameter(parameter)
            println("DEBUG: Single parameter saved successfully")
        } catch (e: Exception) {
            println("DEBUG: Error saving single parameter: ${e.message}")
            e.printStackTrace()
            throw e
        }
    }
    
    suspend fun saveSearchParameters(parameters: List<SearchParameter>) {
        try {
            println("DEBUG: Saving ${parameters.size} parameters")
            searchParameterDao.insertParameters(parameters)
            println("DEBUG: Parameters saved successfully")
        } catch (e: Exception) {
            println("DEBUG: Error saving parameters: ${e.message}")
            e.printStackTrace()
            throw e
        }
    }
    
    suspend fun updateSearchParameter(parameter: SearchParameter) = searchParameterDao.updateParameter(parameter)
    
    suspend fun deleteSearchParameter(parameter: SearchParameter) = searchParameterDao.deleteParameter(parameter)
    
    suspend fun clearAllSearchParameters() = searchParameterDao.deleteAllParameters()
}
