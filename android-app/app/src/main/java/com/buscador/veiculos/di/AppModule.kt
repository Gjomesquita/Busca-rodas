package com.buscador.veiculos.di

import android.content.Context
import com.buscador.veiculos.data.local.VehicleDatabase
import com.buscador.veiculos.data.local.VehicleDao
import com.buscador.veiculos.data.local.SearchParameterDao
import com.buscador.veiculos.data.remote.SitePatternManager
import com.buscador.veiculos.data.remote.InfoExtractHelper
import com.buscador.veiculos.data.remote.ScrapingService
import com.buscador.veiculos.data.repository.VehicleRepository
import com.buscador.veiculos.domain.usecase.ScrapeVehiclesUseCase
import com.buscador.veiculos.domain.usecase.GetParametersUseCase
import com.buscador.veiculos.domain.usecase.SaveParametersUseCase
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import okhttp3.OkHttpClient
import java.util.concurrent.TimeUnit
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object AppModule {
    
    @Provides
    @Singleton
    fun provideOkHttpClient(): OkHttpClient {
        return OkHttpClient.Builder()
            .connectTimeout(30, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .build()
    }
    
    @Provides
    @Singleton
    fun provideVehicleDatabase(@ApplicationContext context: Context): VehicleDatabase {
        return VehicleDatabase.getDatabase(context)
    }
    
    @Provides
    fun provideVehicleDao(database: VehicleDatabase): VehicleDao {
        return database.vehicleDao()
    }
    
    @Provides
    fun provideSearchParameterDao(database: VehicleDatabase): SearchParameterDao {
        return database.searchParameterDao()
    }
    
    @Provides
    @Singleton
    fun provideSitePatternManager(@ApplicationContext context: Context): SitePatternManager {
        return SitePatternManager(context)
    }
    
    @Provides
    @Singleton
    fun provideInfoExtractHelper(): InfoExtractHelper {
        return InfoExtractHelper()
    }
    
    @Provides
    @Singleton
    fun provideScrapingService(
        okHttpClient: OkHttpClient,
        sitePatternManager: SitePatternManager,
        infoExtractHelper: InfoExtractHelper
    ): ScrapingService {
        return ScrapingService(okHttpClient, sitePatternManager, infoExtractHelper)
    }
    
    @Provides
    @Singleton
    fun provideVehicleRepository(
        vehicleDao: VehicleDao,
        searchParameterDao: SearchParameterDao
    ): VehicleRepository {
        return VehicleRepository(vehicleDao, searchParameterDao)
    }
    
    @Provides
    fun provideScrapeVehiclesUseCase(
        scrapingService: ScrapingService,
        vehicleRepository: VehicleRepository,
        sitePatternManager: SitePatternManager
    ): ScrapeVehiclesUseCase {
        return ScrapeVehiclesUseCase(scrapingService, vehicleRepository, sitePatternManager)
    }
    
    @Provides
    fun provideGetParametersUseCase(vehicleRepository: VehicleRepository): GetParametersUseCase {
        return GetParametersUseCase(vehicleRepository)
    }
    
    @Provides
    fun provideSaveParametersUseCase(vehicleRepository: VehicleRepository): SaveParametersUseCase {
        return SaveParametersUseCase(vehicleRepository)
    }
}


