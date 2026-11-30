import React from 'react';

const FilterBar = ({ filterOptions, filters, onFilterChange }) => {
  const handleFilterChange = (key, value) => {
    onFilterChange(prev => ({ ...prev, [key]: value }));
  };

  // Define options as a Map
  const siteOptions = filterOptions.websiteOptions;

  const sortByOptions = new Map([
    ["preco", "Preço"],
    ["data_leilao", "Data do Leilão"],
    ["localizacao", "Localização"],
    ["titulo", "Nome"],
  ]);

  return (
    <div className="filter-bar">
      <div className="filter-group">
        <input
          type="text"
          placeholder="🔍 Buscar por modelo, marca..."
          value={filters.search}
          onChange={(e) => handleFilterChange('search', e.target.value)}
          className="filter-input"
        />
      </div>

      <div className="filter-group">
        <select
          value={filters.site}
          onChange={(e) => handleFilterChange('site', e.target.value)}
          className="filter-select"
        >
          {[...siteOptions.entries()].map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
      </div>

      <div className="filter-group">
        <input
          type="text"
          placeholder="📍 Localização"
          value={filters.location}
          onChange={(e) => handleFilterChange('location', e.target.value)}
          className="filter-input"
        />
      </div>

      <div className="filter-group price-filters">
        <input
          type="number"
          placeholder="Preço mínimo"
          value={filters.minPrice}
          onChange={(e) => handleFilterChange('minPrice', e.target.value)}
          className="price-input"
        />
        <span>-</span>
        <input
          type="number"
          placeholder="Preço máximo"
          value={filters.maxPrice}
          onChange={(e) => handleFilterChange('maxPrice', e.target.value)}
          className="price-input"
        />
      </div>

      <div className="filter-group">
        <select
          value={filters.sortBy}
          onChange={(e) => handleFilterChange('sortBy', e.target.value)}
          className="filter-select"
        >
          {[...sortByOptions.entries()].map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
        
        <button
          onClick={() => handleFilterChange('sortOrder', filters.sortOrder === 'asc' ? 'desc' : 'asc')}
          className="sort-order-btn"
        >
          {filters.sortOrder === 'asc' ? '↑' : '↓'}
        </button>
      </div>
    </div>
  );
};

export default FilterBar;