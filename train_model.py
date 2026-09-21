"""Experimento reproducible con datos SINTÉTICOS. Ejecutar antes de la API."""
from pathlib import Path
import json
import pickle
import hashlib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parent
FEATURES = ['zona', 'dia_semana', 'mes', 'promocion', 'demanda_lag7']
SECTORS = [
    {'sector_id': 1, 'zona': 1, 'sector': 'Centro', 'latitud': -29.95332, 'longitud': -71.33947, 'peso': .38},
    {'sector_id': 2, 'zona': 1, 'sector': 'Guayacán', 'latitud': -29.96680, 'longitud': -71.35500, 'peso': .34},
    {'sector_id': 3, 'zona': 1, 'sector': 'El Llano', 'latitud': -29.96000, 'longitud': -71.33500, 'peso': .28},
    {'sector_id': 4, 'zona': 2, 'sector': 'Peñuelas', 'latitud': -29.94300, 'longitud': -71.30600, 'peso': .56},
    {'sector_id': 5, 'zona': 2, 'sector': 'La Herradura', 'latitud': -29.98605, 'longitud': -71.36303, 'peso': .44},
    {'sector_id': 6, 'zona': 3, 'sector': 'Tierras Blancas', 'latitud': -29.96588, 'longitud': -71.25587, 'peso': 1.0},
    {'sector_id': 7, 'zona': 4, 'sector': 'Parte Alta', 'latitud': -29.95000, 'longitud': -71.34550, 'peso': .52},
    {'sector_id': 8, 'zona': 4, 'sector': 'San Juan', 'latitud': -29.97000, 'longitud': -71.32500, 'peso': .48},
]

def generate_data():
    rng = np.random.default_rng(42)
    rows = []
    for zona in range(1, 5):
        history = []
        for date in pd.date_range('2023-01-01', '2024-12-31'):
            promo = int(rng.random() < .2)
            demand = max(0, 75 + zona*12 + 18*(date.dayofweek >= 5)
                         + 22*promo + 12*np.sin(2*np.pi*date.month/12) + rng.normal(0, 8))
            if len(history) >= 7:
                rows.append([date, zona, date.dayofweek, date.month, promo, history[-7], demand])
            history.append(demand)
    return pd.DataFrame(rows, columns=['fecha', *FEATURES, 'demanda']).sort_values(['fecha','zona']).reset_index(drop=True)


def generate_sector_data(route_data):
    """Desagrega cada total de ruta entre puntos sectoriales referenciales."""
    rng = np.random.default_rng(84)
    rows = []
    for route in route_data.itertuples(index=False):
        sectors = [sector for sector in SECTORS if sector['zona'] == route.zona]
        raw = np.array([sector['peso'] * max(.72, 1 + rng.normal(0, .06)) for sector in sectors])
        shares = raw / raw.sum()
        for sector, share in zip(sectors, shares):
            rows.append({
                'fecha': route.fecha, 'sector_id': sector['sector_id'], 'sector': sector['sector'],
                'zona': route.zona, 'latitud': sector['latitud'], 'longitud': sector['longitud'],
                'promocion': route.promocion, 'demanda_sector': round(route.demanda * share, 3),
                'participacion_ruta': round(float(share), 5),
            })
    return pd.DataFrame(rows).sort_values(['fecha', 'zona', 'sector_id']).reset_index(drop=True)

def scores(y, pred):
    return {'MAE': float(mean_absolute_error(y,pred)),
            'RMSE': float(np.sqrt(mean_squared_error(y,pred))), 'R2': float(r2_score(y,pred))}


def segment_scores(frame, columns):
    """Métricas de test por segmento. No se usan para seleccionar el modelo."""
    rows = []
    for values, group in frame.groupby(columns, dropna=False):
        values = values if isinstance(values, tuple) else (values,)
        row = {column: value.item() if hasattr(value, 'item') else value
               for column, value in zip(columns, values)}
        row['filas'] = int(len(group))
        row.update(scores(group.demanda, group.prediccion))
        rows.append(row)
    return sorted(rows, key=lambda row: tuple(row[column] for column in columns))

def train():
    (ROOT/'data').mkdir(exist_ok=True)
    (ROOT/'artifacts').mkdir(exist_ok=True)
    df = generate_data()
    df.to_csv(ROOT/'data/demanda_sintetica.csv',index=False)
    sector_df = generate_sector_data(df)
    sector_df.to_csv(ROOT/'data/demanda_sector_sintetica.csv', index=False)
    pd.DataFrame(SECTORS).to_csv(ROOT/'data/sectores_coquimbo.csv', index=False)
    dates = df.fecha.unique()
    cutoff = dates[int(len(dates)*.8)]
    dev, test = df[df.fecha < cutoff], df[df.fecha >= cutoff]
    prep = ColumnTransformer([('categorias', OneHotEncoder(handle_unknown='ignore', sparse_output=False), FEATURES[:3])], remainder='passthrough')
    candidates = {'Lineal': make_pipeline(prep, LinearRegression())}
    for depth in [6, 12]:
        for leaf in [2, 5]:
            candidates[f'RF_depth{depth}_leaf{leaf}'] = make_pipeline(clone(prep), RandomForestRegressor(n_estimators=100,max_depth=depth,min_samples_leaf=leaf,random_state=42,n_jobs=1))
    cv, boundaries = {}, []
    devdates = dev.fecha.unique()
    splits = list(TimeSeriesSplit(n_splits=5).split(devdates))
    for a,b in splits:
        boundaries.append({'train_end':str(pd.Timestamp(devdates[a[-1]]).date()),'validation_start':str(pd.Timestamp(devdates[b[0]]).date()),'validation_end':str(pd.Timestamp(devdates[b[-1]]).date())})
    for name, model in candidates.items():
        folds = []
        for a,b in splits:
            tr, va = dev[dev.fecha.isin(devdates[a])], dev[dev.fecha.isin(devdates[b])]
            estimator = clone(model).fit(tr[FEATURES],tr.demanda)
            folds.append(scores(va.demanda, np.maximum(0,estimator.predict(va[FEATURES]))))
        cv[name] = {'MAE_media':float(np.mean([f['MAE'] for f in folds])), 'folds':folds}
    selected = min(cv,key=lambda n:cv[n]['MAE_media'])
    model = clone(candidates[selected]).fit(dev[FEATURES],dev.demanda)
    transformed_names = model.named_steps['columntransformer'].get_feature_names_out()
    estimator = model.steps[-1][1]
    if hasattr(estimator, 'coef_'):
        effects = sorted(
            ({'variable': str(name), 'coeficiente': float(coefficient)}
             for name, coefficient in zip(transformed_names, estimator.coef_)),
            key=lambda item: abs(item['coeficiente']), reverse=True,
        )[:10]
        effects_note = 'Coeficientes del modelo lineal; describen asociación condicional, no causalidad. Categorías one-hot y escalas distintas limitan comparaciones directas.'
    else:
        effects = sorted(
            ({'variable': str(name), 'importancia': float(importance)}
             for name, importance in zip(transformed_names, estimator.feature_importances_)),
            key=lambda item: item['importancia'], reverse=True,
        )[:10]
        effects_note = 'Importancia por impureza de Random Forest; no equivale a efecto causal.'
    pred = np.maximum(0,model.predict(test[FEATURES]))
    evaluated = test.assign(prediccion=pred, error_absoluto=np.abs(test.demanda - pred),
                            tipo_dia=np.where(test.dia_semana >= 5, 'fin_de_semana', 'laboral'))
    by_zone = segment_scores(evaluated, ['zona'])
    by_promotion = segment_scores(evaluated, ['promocion'])
    by_day_type = segment_scores(evaluated, ['tipo_dia'])
    candidates_summary = [
        {'modelo': name, 'MAE_validacion_media': values['MAE_media']}
        for name, values in sorted(cv.items(), key=lambda item: item[1]['MAE_media'])
    ]
    worst_errors = (evaluated.sort_values('error_absoluto', ascending=False)
                    [['fecha', *FEATURES, 'demanda', 'prediccion', 'error_absoluto']]
                    .head(10).copy())
    worst_errors['fecha'] = worst_errors['fecha'].dt.strftime('%Y-%m-%d')
    result = {'datos':'SINTÉTICOS, no representan operación real de NexaFlow','semilla':42,
              'filas':len(df),'entrenamiento':len(dev),'test':len(test),
              'filas_sectoriales':len(sector_df),'sectores_referenciales':len(SECTORS),
              'catalogo_sectores': [{key: value for key, value in sector.items() if key != 'peso'}
                                     for sector in SECTORS],
              'test_desde':str(pd.Timestamp(cutoff).date()),'cv':cv,'fold_dates':boundaries,
              'comparacion_modelos':candidates_summary,
              'seleccionado':selected,'test_metricas':scores(test.demanda,pred),
              'efectos_modelo':effects,'interpretacion_efectos':effects_note,
              'baseline_lag7_test':scores(test.demanda,test.demanda_lag7),
              'metricas_por_zona':by_zone,
              'metricas_por_promocion':by_promotion,
              'metricas_por_tipo_dia':by_day_type,
              'mayores_errores_test':worst_errors.to_dict(orient='records'),
              'protocolo':'Predicción diaria con demanda observada de hace 7 días disponible; no pronóstico multihorizonte.'}
    with (ROOT/'artifacts/modelo.pkl').open('wb') as f:
        pickle.dump({'model':model,'features':FEATURES,'name':selected},f)
    result['modelo_sha256'] = hashlib.sha256((ROOT/'artifacts/modelo.pkl').read_bytes()).hexdigest()
    (ROOT/'artifacts/metricas.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    evaluated.to_csv(ROOT/'artifacts/predicciones_test.csv',index=False)
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__ == '__main__':
    train()
