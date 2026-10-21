package com.buscador.veiculos.data.remote

import com.buscador.veiculos.domain.model.SitePattern
import org.jsoup.nodes.Element
import org.jsoup.select.Elements
import java.util.regex.Pattern
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class InfoExtractHelper @Inject constructor() {
    
    fun extractInfo(container: Element, pattern: SitePattern, siteName: String, model: String): Map<String, Any>? {
        return try {
            val carInfo = mutableMapOf<String, Any>()
            
            carInfo["titulo"] = extractWithFallback(container, pattern, "title") ?: ""
            carInfo["link"] = extractLink(container, pattern)
            carInfo["preco"] = extractPriceWithFallback(container, pattern)
            carInfo["localizacao"] = extractWithFallback(container, pattern, "location") ?: ""
            carInfo["imagem"] = extractImage(container, pattern)
            carInfo["detalhes"] = extractDetails(container, pattern)
            carInfo["data_leilao"] = extractWithFallback(container, pattern, "data_leilao") ?: ""
            carInfo["site"] = siteName
            carInfo["modelo"] = model
            
            carInfo
        } catch (e: Exception) {
            null
        }
    }
    
    private fun extractLink(container: Element, pattern: SitePattern): String {
        val selector = pattern.selectors["link"] ?: "a[href]"
        val element = container.selectFirst(selector) ?: container
        
        val href = element.attr("href")
        val baseUrl = pattern.baseUrl
        
        return when {
            href.startsWith("/") -> baseUrl + href
            href.startsWith("http") -> href
            href.isNotEmpty() -> baseUrl + "/" + href
            else -> "#"
        }
    }
    
    private fun extractDetails(container: Element, pattern: SitePattern): String {
        val detailsSelector = pattern.selectors["details"] ?: return ""
        if (detailsSelector.isEmpty()) return ""
        
        val detailsContainer = container.selectFirst(detailsSelector) ?: return ""
        val detailItemsSelector = pattern.selectors["detail_items"] ?: ""
        
        val details = mutableListOf<String>()
        
        if (detailItemsSelector.isNotEmpty()) {
            val detailItems = detailsContainer.select(detailItemsSelector)
            for (item in detailItems) {
                val text = item.text().trim()
                if (text.isNotEmpty()) {
                    val detailType = identifyDetailType(text, pattern)
                    if (detailType != null) {
                        details.add("$detailType: $text")
                    } else {
                        details.add(text)
                    }
                }
            }
        }
        
        return if (details.isEmpty()) {
            detailsContainer.text().trim()
        } else {
            details.joinToString(" | ")
        }
    }
    
    private fun identifyDetailType(text: String, pattern: SitePattern): String? {
        val textLower = text.lowercase()
        
        // Check pattern-specific field mapping
        pattern.detailFields?.forEach { (fieldKey, fieldTerms) ->
            fieldTerms.forEach { term ->
                if (term.lowercase() in textLower) {
                    return fieldKey
                }
            }
        }
        
        // Fallback: generic identification
        return when {
            textLower.contains("km") || textLower.contains("quilômetros") || textLower.contains("kilometros") || textLower.contains("rodados") -> "km"
            textLower.contains("cor") || textLower.contains("color") || textLower.contains("pintura") -> "cor"
            textLower.contains("motor") || textLower.contains("cc") || textLower.contains("cilindros") || textLower.contains("1.0") || textLower.contains("2.0") -> "motor"
            textLower.contains("portas") || textLower.contains("porta") || textLower.contains("door") -> "portas"
            textLower.contains("câmbio") || textLower.contains("cambio") || textLower.contains("automático") || textLower.contains("manual") -> "cambio"
            textLower.contains("ano") || textLower.contains("modelo") || textLower.contains("fabricação") -> "ano"
            else -> null
        }
    }
    
    private fun extractImage(container: Element, pattern: SitePattern): String {
        val selector = pattern.selectors["image"] ?: "img[src]"
        val element = container.selectFirst(selector) ?: return ""
        
        val dataSrc = element.attr("data-src")
        val src = element.attr("src")
        
        return when {
            dataSrc.isNotEmpty() -> dataSrc
            src.isNotEmpty() -> src
            else -> {
                val style = element.attr("style")
                val pattern = Pattern.compile("url\\(['\"]([^'\"]+)['\"]\\)")
                val matcher = pattern.matcher(style)
                if (matcher.find()) matcher.group(1) else ""
            }
        }
    }
    
    private fun extractWithFallback(container: Element, pattern: SitePattern, field: String): String? {
        val selectors = pattern.selectors[field]?.split(", ") ?: emptyList()
        
        for (selector in selectors) {
            if (selector.isNotBlank()) {
                try {
                    val element = container.selectFirst(selector.trim())
                    if (element != null) {
                        val text = element.text().trim()
                        if (text.isNotEmpty()) {
                            return text
                        }
                    }
                } catch (e: Exception) {
                    continue
                }
            }
        }
        
        // Apply fallback strategies if available
        pattern.fallbackStrategies?.get(field)?.let { strategies ->
            for (strategy in strategies) {
                val result = applyFallbackStrategy(container, strategy)
                if (result != null) return result
            }
        }
        
        return null
    }
    
    private fun applyFallbackStrategy(container: Element, strategy: Map<String, String>): String? {
        return try {
            val selector = strategy["selector"] ?: return null
            val element = container.selectFirst(selector) ?: return null
            val text = element.text().trim()
            if (text.isNotEmpty()) text else null
        } catch (e: Exception) {
            null
        }
    }
    
    private fun extractPriceWithFallback(container: Element, pattern: SitePattern): Double {
        val priceText = extractWithFallback(container, pattern, "price") ?: return 0.0
        
        if (priceText == "N/A") return 0.0
        
        // Clean and extract numeric value
        val cleanPrice = priceText.replace(Regex("[^\\d,.]"), "")
            .replace(".", "")
            .split(",")[0]
        
        return try {
            cleanPrice.toDouble()
        } catch (e: NumberFormatException) {
            0.0
        }
    }
}

