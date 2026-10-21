package com.buscador.veiculos.data.local

import androidx.room.*
import com.buscador.veiculos.domain.model.Vehicle
import kotlinx.coroutines.flow.Flow

@Dao
interface VehicleDao {
    @Query("SELECT * FROM vehicles ORDER BY scrapedAt DESC")
    fun getAllVehicles(): Flow<List<Vehicle>>
    
    @Query("SELECT * FROM vehicles WHERE site = :site ORDER BY scrapedAt DESC")
    fun getVehiclesBySite(site: String): Flow<List<Vehicle>>
    
    @Query("SELECT * FROM vehicles WHERE titulo LIKE '%' || :searchTerm || '%' OR localizacao LIKE '%' || :searchTerm || '%' ORDER BY scrapedAt DESC")
    fun searchVehicles(searchTerm: String): Flow<List<Vehicle>>
    
    @Query("SELECT * FROM vehicles WHERE preco BETWEEN :minPrice AND :maxPrice ORDER BY scrapedAt DESC")
    fun getVehiclesByPriceRange(minPrice: Double, maxPrice: Double): Flow<List<Vehicle>>
    
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertVehicles(vehicles: List<Vehicle>)
    
    @Query("DELETE FROM vehicles")
    suspend fun deleteAllVehicles()
    
    @Query("SELECT COUNT(*) FROM vehicles")
    suspend fun getVehicleCount(): Int
}

