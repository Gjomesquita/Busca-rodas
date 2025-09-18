import React from 'react';
import VehicleCard from './VehicleCard';

const ResultsGrid = ({ results, loading }) => {
  if (loading) {
    return (
      <div className="loading">
        <p>Carregando resultados...</p>
      </div>
    );
  }
  else if (results.length === 0) {
    return (
      <div className="no-results">
        <h2>Nenhum resultado encontrado</h2>
        <p>Tente ajustar os filtros ou buscar por outros termos</p>
      </div>
    );
  }

  return (
    <div className="results-grid">
      {results.map((item, index) => (
        <VehicleCard key={`${item.id}-${index}`} item={item} />
      ))}
    </div>
  );
};

export default ResultsGrid;