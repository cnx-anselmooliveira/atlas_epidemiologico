// Fixtures das telas de análise e da Argentina (backend mock), coerentes com as golds reais:
// - Argentina: 4 províncias (Misiones, Córdoba, Buenos Aires, CABA) com casos confirmados de 2022 a
//   2026 (SE 20). Com só 4 anos de referência com casos, o canal de 2026 é "histórico curto".
// - Nacional da Argentina = soma das províncias + 1 caso sem província por semana.
// - Anuais = soma das semanas de cada país (como as golds *_anual).
// - Perfil: Brasil por sexo (F, M, I) e faixa etária, só prováveis, somando os prováveis do ano
//   de cada UF; Argentina por faixa etária da fonte, sexo nulo.
import { GERADO_EM, semanas } from './fixtures.mjs';

export const PROVINCIAS = {
	N: { nome: 'Misiones', pop: 1_300_000, escala: 120 },
	X: { nome: 'Córdoba', pop: 3_900_000, escala: 200 },
	B: { nome: 'Buenos Aires', pop: 17_500_000, escala: 500 },
	C: { nome: 'Ciudad Autónoma de Buenos Aires', pop: 3_100_000, escala: 150 },
};
const ESCALA_ANO_AR = { 2022: 0.05, 2023: 0.8, 2024: 3.0, 2025: 0.2, 2026: 0.1 };

function casosAr(uf, ano, semana) {
	const pico = Math.exp(-((semana - 14) ** 2) / 50);
	return Math.round(PROVINCIAS[uf].escala * (ESCALA_ANO_AR[ano] ?? 0) * (0.02 + pico));
}

function argentina() {
	const provincia = [];
	const nacional = [];
	const popTotal = Object.values(PROVINCIAS).reduce((s, p) => s + p.pop, 0);
	for (const s of semanas().filter((x) => x.epi_year >= 2022)) {
		const daSemana = Object.entries(PROVINCIAS).map(([uf, p]) => {
			const casos = casosAr(uf, s.epi_year, s.epi_week);
			return {
				uf,
				province_name: p.nome,
				...s,
				confirmed_cases: casos,
				pregnancy_cases: Math.round(casos * 0.01),
				population: p.pop,
				population_year: s.epi_year,
				population_origin: 'projecao_indec',
				incidence: (casos / p.pop) * 100_000,
				gold_generated_at: GERADO_EM,
			};
		});
		provincia.push(...daSemana);
		const conhecidos = daSemana.reduce((t, l) => t + l.confirmed_cases, 0);
		nacional.push({
			...s,
			confirmed_cases: conhecidos + 1,
			unknown_province_cases: 1,
			pregnancy_cases: daSemana.reduce((t, l) => t + l.pregnancy_cases, 0),
			population: popTotal,
			population_year: s.epi_year,
			population_origin: 'projecao_indec',
			incidence: ((conhecidos + 1) / popTotal) * 100_000,
			gold_generated_at: GERADO_EM,
		});
	}
	return { provincia, nacional };
}

/** Soma das semanas por região e ano (como gold_dengue_casos_uf_anual / _provincia_anual_argentina). */
function anual(linhas, contagens, extra = () => ({})) {
	const grupos = new Map();
	for (const l of linhas) {
		const chave = `${l.uf}|${l.epi_year}`;
		grupos.set(chave, [...(grupos.get(chave) ?? []), l]);
	}
	return [...grupos.values()].map((g) => {
		const soma = Object.fromEntries(contagens.map((c) => [c, g.reduce((t, l) => t + l[c], 0)]));
		const primeira = g[0];
		const casos = soma.probable_cases ?? soma.confirmed_cases;
		return {
			uf: primeira.uf,
			...extra(primeira),
			epi_year: primeira.epi_year,
			weeks: g.length,
			...soma,
			population: primeira.population,
			population_year: primeira.population_year,
			population_origin: primeira.population_origin,
			incidence: (casos / primeira.population) * 100_000,
			gold_generated_at: GERADO_EM,
		};
	});
}

const FAIXAS_BR = ['<1', '1-4', '5-9', '10-14', '15-19', '20-49', '50-64', '65+', 'ignorada'];
const PESO_FAIXA_BR = [0.01, 0.03, 0.05, 0.07, 0.1, 0.45, 0.18, 0.1, 0.01];
const PESO_SEXO = { F: 0.54, M: 0.44, I: 0.02 };

/** Divide `total` pelos pesos em inteiros que somam exatamente `total` (resto no maior peso). */
function dividir(total, pesos) {
	const partes = pesos.map((p) => Math.floor(total * p));
	const maior = pesos.indexOf(Math.max(...pesos));
	partes[maior] += total - partes.reduce((a, b) => a + b, 0);
	return partes;
}

function perfilBrasil(anuais) {
	const linhas = [];
	for (const a of anuais) {
		const porSexo = dividir(a.probable_cases, Object.values(PESO_SEXO));
		Object.keys(PESO_SEXO).forEach((sexo, i) => {
			const porFaixa = dividir(porSexo[i], PESO_FAIXA_BR);
			FAIXAS_BR.forEach((faixa, j) => {
				linhas.push({
					epi_year: a.epi_year,
					uf: a.uf,
					sex: sexo,
					age_band: faixa,
					probable_cases: porFaixa[j],
					alarm_cases: Math.round(porFaixa[j] * 0.01),
					severe_cases: Math.round(porFaixa[j] * 0.001),
					deaths: Math.round(porFaixa[j] * 0.0005),
					gold_generated_at: GERADO_EM,
				});
			});
		});
	}
	return linhas;
}

const FAIXAS_AR = [
	['01', 'Menores de 1 año'],
	['02', 'De 1 a 9 años'],
	['03', 'De 10 a 19 años'],
	['04', 'De 20 a 39 años'],
	['05', 'De 40 a 64 años'],
	['06', 'Mayores de 65 años'],
];
const PESO_FAIXA_AR = [0.01, 0.09, 0.2, 0.4, 0.24, 0.06];

function perfilArgentina(anuais) {
	return anuais.flatMap((a) => {
		const partes = dividir(a.confirmed_cases, PESO_FAIXA_AR);
		return FAIXAS_AR.map(([codigo, faixa], i) => ({
			epi_year: a.epi_year,
			uf: a.uf,
			sex: null,
			age_group_code: codigo,
			age_band: faixa,
			confirmed_cases: partes[i],
			gold_generated_at: GERADO_EM,
		}));
	});
}

const CONTAGENS_BR = ['notified_cases', 'probable_cases', 'confirmed_cases', 'alarm_cases', 'severe_cases', 'deaths'];

/** FeatureCollection no formato da API (/geo/ar): um quadrado por província, `name` = código. */
function geoArgentina() {
	const quadrado = (oeste, sul) => [[[oeste, sul], [oeste + 2, sul], [oeste + 2, sul + 2], [oeste, sul + 2], [oeste, sul]]];
	const cantos = { N: [-56, -28], X: [-65, -33], B: [-62, -38], C: [-58.6, -34.8] };
	return {
		type: 'FeatureCollection',
		features: Object.entries(PROVINCIAS).map(([uf, p]) => ({
			type: 'Feature',
			properties: { name: uf, fullName: p.nome },
			geometry: { type: 'MultiPolygon', coordinates: [quadrado(...cantos[uf])] },
		})),
	};
}

/** Tabelas das rotas por país, a partir das fixtures do Brasil (uf, brasil). */
export function gerarAnalises({ uf }) {
	const ar = argentina();
	const anualBr = anual(uf, CONTAGENS_BR).map((a) => ({
		...a,
		case_fatality_pct: a.probable_cases ? (a.deaths / a.probable_cases) * 100 : null,
	}));
	const anualAr = anual(ar.provincia, ['confirmed_cases', 'pregnancy_cases'], (l) => ({ province_name: l.province_name }));
	return {
		provinciaAr: ar.provincia,
		nacionalAr: ar.nacional,
		anualBr,
		anualAr,
		perfilBr: perfilBrasil(anualBr),
		perfilAr: perfilArgentina(anualAr),
		geoAr: geoArgentina(),
	};
}
