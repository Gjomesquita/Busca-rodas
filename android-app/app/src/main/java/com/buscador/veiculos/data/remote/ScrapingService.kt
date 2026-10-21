package com.buscador.veiculos.data.remote

import com.buscador.veiculos.domain.model.SearchParameter
import com.buscador.veiculos.domain.model.SitePattern
import com.buscador.veiculos.domain.model.Vehicle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.jsoup.Jsoup
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class ScrapingService @Inject constructor(
    private val okHttpClient: OkHttpClient,
    private val patternManager: SitePatternManager,
    private val infoExtractHelper: InfoExtractHelper
) {
    
    suspend fun scrapeSite(siteName: String, params: List<SearchParameter>): List<Vehicle> = withContext(Dispatchers.IO) {
        val pattern = patternManager.getSitePattern(siteName) ?: return@withContext emptyList()
        val allOffers = mutableListOf<Vehicle>()
        
        for (param in params) {
            val url = patternManager.buildSearchUrl(siteName, param)
            if (url.isEmpty()) continue
            
            println("Buscando modelo: ${param.modelo} na url: $url")
            
            try {
                // Random delay between requests
                delay((2000..5000).random().toLong())
                
                val request = Request.Builder()
                    .url(url)
                    .addHeader("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36")
                    .addHeader("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8")
                    .addHeader("Accept-Language", "pt-BR,pt;q=0.9,en;q=0.8")
                    .build()
                
                val response = okHttpClient.newCall(request).execute()
                
                if (response.isSuccessful) {
                    val html = response.body?.string() ?: ""
                    val results = organizeResults(html, pattern, siteName, param.modelo)
                    println("🎯 Ofertas encontradas: ${results.size}")
                    allOffers.addAll(results)
                } else {
                    println("Erro HTTP ${response.code} para $siteName")
                }
                
                response.close()
            } catch (e: Exception) {
                println("Erro ao acessar $siteName: ${e.message}")
            }
        }
        
        allOffers
    }
    
    private fun organizeResults(html: String, pattern: SitePattern, siteName: String, model: String): List<Vehicle> {
        val soup = Jsoup.parse(html)
        val results = mutableListOf<Vehicle>()
        val containerSelector = pattern.selectors["container"] ?: return emptyList()
        
        val containers = soup.select(containerSelector)
        
        for (container in containers) {
            val info = infoExtractHelper.extractInfo(container, pattern, siteName, model)
            if (info != null) {
                val vehicle = Vehicle(
                    id = UUID.randomUUID().toString(),
                    titulo = info["titulo"] as? String ?: "",
                    preco = info["preco"] as? Double ?: 0.0,
                    localizacao = info["localizacao"] as? String ?: "",
                    site = info["site"] as? String ?: "",
                    modelo = info["modelo"] as? String ?: "",
                    link = info["link"] as? String ?: "",
                    imagem = info["imagem"] as? String ?: "",
                    detalhes = info["detalhes"] as? String ?: "",
                    dataLeilao = info["data_leilao"] as? String
                )
                results.add(vehicle)
            }
        }
        
        return results
    }
}



