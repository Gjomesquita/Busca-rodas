package com.buscador.veiculos.data.local

import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import android.content.Context
import com.buscador.veiculos.domain.model.SearchParameter
import com.buscador.veiculos.domain.model.Vehicle

@Database(
    entities = [Vehicle::class, SearchParameter::class],
    version = 2,
    exportSchema = false
)
abstract class VehicleDatabase : RoomDatabase() {
    abstract fun vehicleDao(): VehicleDao
    abstract fun searchParameterDao(): SearchParameterDao
    
    companion object {
        @Volatile
        private var INSTANCE: VehicleDatabase? = null
        
        fun getDatabase(context: Context): VehicleDatabase {
            return INSTANCE ?: synchronized(this) {
                val instance = Room.databaseBuilder(
                    context.applicationContext,
                    VehicleDatabase::class.java,
                    "vehicle_database"
                )
                .fallbackToDestructiveMigration()
                .build()
                INSTANCE = instance
                instance
            }
        }
    }
}
