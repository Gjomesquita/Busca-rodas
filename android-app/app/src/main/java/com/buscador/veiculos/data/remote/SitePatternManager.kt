package com.buscador.veiculos.data.remote

import android.content.Context
import com.buscador.veiculos.domain.model.SearchParameter
import com.buscador.veiculos.domain.model.SitePattern
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class SitePatternManager @Inject constructor(
    private val context: Context
) {
    private val patterns: Map<String, SitePattern> by lazy {
        loadPatternsFromAssets()
    }
    
    fun getAllSites(): List<String> = patterns.keys.toList()
    
    fun getSitePattern(siteName: String): SitePattern? = patterns[siteName]
    
    fun buildSearchUrl(siteName: String, params: SearchParameter): String {
        val pattern = patterns[siteName] ?: return ""
        
        val queryParams = mutableMapOf<String, String>()
        
        if (params.marca.isNotBlank()) {
            queryParams["marca"] = params.marca
        }
        if (params.modelo.isNotBlank()) {
            queryParams["modelo"] = params.modelo
        }
        if (params.anoMin != null) {
            queryParams["ano_min"] = params.anoMin.toString()
        }
        if (params.anoMax != null) {
            queryParams["ano_max"] = params.anoMax.toString()
        }
        if (params.precoMin != null) {
            queryParams["preco_min"] = params.precoMin.toString()
        }
        if (params.precoMax != null) {
            queryParams["preco_max"] = params.precoMax.toString()
        }
        if (params.localizacao.isNotBlank()) {
            queryParams["localizacao"] = params.localizacao
        }
        
        // Build variables and query
        val variables = pattern.variablesTemplate.format(queryParams)
        val query = pattern.queryTemplate.format(queryParams)
        
        // Build final URL
        return pattern.searchUrl
            .replace("{variables}", variables)
            .replace("{query}", query)
    }
    
    private fun loadPatternsFromAssets(): Map<String, SitePattern> {
        return try {
            val jsonString = context.assets.open("site_patterns.json").bufferedReader().use { it.readText() }
            val jsonObject = JSONObject(jsonString)
            val sitesObject = jsonObject.getJSONObject("sites")
            val patternsMap = mutableMapOf<String, SitePattern>()
            
            sitesObject.keys().forEach { siteName ->
                val siteObject = sitesObject.getJSONObject(siteName)
                val selectors = mutableMapOf<String, String>()
                val selectorsObject = siteObject.getJSONObject("selectors")
                selectorsObject.keys().forEach { key ->
                    selectors[key] = selectorsObject.getString(key)
                }
                
                val detailFields = if (siteObject.has("detail_fields")) {
                    val detailFieldsObject = siteObject.getJSONObject("detail_fields")
                    val detailFieldsMap = mutableMapOf<String, List<String>>()
                    detailFieldsObject.keys().forEach { key ->
                        val array = detailFieldsObject.getJSONArray(key)
                        val list = mutableListOf<String>()
                        for (i in 0 until array.length()) {
                            list.add(array.getString(i))
                        }
                        detailFieldsMap[key] = list
                    }
                    detailFieldsMap
                } else null
                
                val fallbackStrategies = if (siteObject.has("fallback_strategies")) {
                    val fallbackObject = siteObject.getJSONObject("fallback_strategies")
                    val fallbackMap = mutableMapOf<String, List<Map<String, String>>>()
                    fallbackObject.keys().forEach { key ->
                        val array = fallbackObject.getJSONArray(key)
                        val list = mutableListOf<Map<String, String>>()
                        for (i in 0 until array.length()) {
                            val strategyObject = array.getJSONObject(i)
                            val strategyMap = mutableMapOf<String, String>()
                            strategyObject.keys().forEach { strategyKey ->
                                strategyMap[strategyKey] = strategyObject.getString(strategyKey)
                            }
                            list.add(strategyMap)
                        }
                        fallbackMap[key] = list
                    }
                    fallbackMap
                } else null
                
                val pattern = SitePattern(
                    baseUrl = siteObject.getString("base_url"),
                    searchUrl = siteObject.getString("search_url"),
                    selectors = selectors,
                    variablesTemplate = siteObject.getString("variables_template"),
                    queryTemplate = siteObject.getString("query_template"),
                    detailFields = detailFields,
                    fallbackStrategies = fallbackStrategies
                )
                
                patternsMap[siteName] = pattern
            }
            
            patternsMap
        } catch (e: IOException) {
            emptyMap()
        }
    }
}

