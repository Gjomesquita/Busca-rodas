package com.buscador.veiculos.data.local

import androidx.room.*
import com.buscador.veiculos.domain.model.SearchParameter
import kotlinx.coroutines.flow.Flow

@Dao
interface SearchParameterDao {
    @Query("SELECT * FROM search_parameters ORDER BY id ASC")
    fun getAllParameters(): Flow<List<SearchParameter>>
    
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertParameter(parameter: SearchParameter)
    
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertParameters(parameters: List<SearchParameter>)
    
    @Update
    suspend fun updateParameter(parameter: SearchParameter)
    
    @Delete
    suspend fun deleteParameter(parameter: SearchParameter)
    
    @Query("DELETE FROM search_parameters")
    suspend fun deleteAllParameters()
}

