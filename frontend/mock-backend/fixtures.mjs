// Fixtures do backend mock: pequenas, determinísticas e coerentes com as golds reais.
// - 4 UFs (SP, MG, RJ, AC) × semanas epidemiológicas de 2018 a 2026 (2026 até a semana 20,
//   ou seja, ano corrente incompleto). 2018–2023 existem para o canal endêmico ter 8 anos de
//   referência; RJ tem esses anos baixos, para ficar acima do esperado em 2026.
// - Brasil = soma das 4 UFs na mesma semana (na gold real, das 27)
// Mesmas colunas devolvidas pelas rotas do backend (backend/app/tables.py).

export const UFS = { SP: 46_000_000, MG: 21_000_000, RJ: 17_000_000, AC: 900_000 };
const PRIMEIRA_SEMANA = '2017-12-31'; // domingo da semana 1 de 2018
const ULTIMA = { ano: 2026, semana: 20 };
export const GERADO_EM = '2026-11-17T04:01:34.792722+00:00';

const DIA = 86_400_000;

function isoDia(ms) {
	return new Date(ms).toISOString().slice(0, 10);
}

/** Ano epidemiológico = ano da quarta-feira da semana. */
function anoEpi(inicioMs) {
	return new Date(inicioMs + 3 * DIA).getUTCFullYear();
}

export function semanas() {
	const lista = [];
	let ms = Date.parse(`${PRIMEIRA_SEMANA}T00:00:00Z`);
	let ano = anoEpi(ms);
	let semana = 0;
	for (;;) {
		const a = anoEpi(ms);
		semana = a === ano ? semana + 1 : 1;
		ano = a;
		if (ano > ULTIMA.ano || (ano === ULTIMA.ano && semana > ULTIMA.semana)) break;
		lista.push({ week_start: isoDia(ms), epi_year: ano, epi_week: semana });
		ms += 7 * DIA;
	}
	return lista;
}

/** Curva sazonal com pico perto da semana 12; cada UF e cada ano com escala própria. */
function casos(uf, ano, semana) {
	const escalaUf = { SP: 900, MG: 700, RJ: 300, AC: 40 }[uf];
	const escalaAno = { 2018: 0.5, 2019: 1.2, 2020: 0.6, 2021: 0.3, 2022: 0.8, 2023: 1.1, 2024: 2.0, 2025: 1.0, 2026: 0.6 }[ano] ?? 1;
	const fatorRj = uf === 'RJ' && ano < 2024 ? 0.3 : 1;
	const pico = Math.exp(-((semana - 12) ** 2) / 60);
	return Math.round(escalaUf * escalaAno * fatorRj * (0.05 + pico));
}

// Qualidade do dado: frações escolhidas para cair em faixas diferentes da página de qualidade
// (2026 em andamento com muita notificação sem classificação final; AC com UF de residência
// ausente e inconclusivas; RJ com data dos sintomas substituída; MG com código fora do dicionário).
const SEM_CLASSIFICACAO = { 2024: 0.02, 2025: 0.04, 2026: 0.25 };
const INCONCLUSIVAS = { SP: 0.02, MG: 0.03, RJ: 0.04, AC: 0.12 };
const DATA_SUBSTITUIDA = { SP: 0.01, MG: 0.015, RJ: 0.06, AC: 0.03 };
const UF_AUSENTE = { SP: 0.001, MG: 0.002, RJ: 0.004, AC: 0.025 };
const CONTAGENS = [
	'notified_cases',
	'probable_cases',
	'discarded_cases',
	'confirmed_cases',
	'alarm_cases',
	'severe_cases',
	'inconclusive_cases',
	'investigation_cases',
	'other_cases',
	'deaths',
	'date_fallback_cases',
	'place_fallback_cases',
];

function linhaUf(base, casosProvaveis, populacao) {
	const { uf, epi_year: ano } = base;
	const notificadas = Math.round(casosProvaveis * 1.4);
	return {
		...base,
		notified_cases: notificadas,
		probable_cases: casosProvaveis,
		discarded_cases: notificadas - casosProvaveis,
		confirmed_cases: Math.round(casosProvaveis * 0.6),
		alarm_cases: Math.round(casosProvaveis * 0.01),
		severe_cases: Math.round(casosProvaveis * 0.001),
		inconclusive_cases: Math.round(casosProvaveis * INCONCLUSIVAS[uf]),
		investigation_cases: Math.round(casosProvaveis * (SEM_CLASSIFICACAO[ano] ?? 0.05)),
		other_cases: uf === 'MG' && ano === 2025 ? Math.round(notificadas * 0.008) : 0,
		deaths: Math.round(casosProvaveis * 0.0005),
		date_fallback_cases: Math.round(notificadas * DATA_SUBSTITUIDA[uf]),
		place_fallback_cases: Math.round(notificadas * UF_AUSENTE[uf]),
		population: populacao,
		population_year: ano,
		population_origin: ano >= 2026 ? 'extrapolado' : 'estimativa',
		incidence: (casosProvaveis / populacao) * 100_000,
		gold_generated_at: GERADO_EM,
	};
}

/** Brasil = soma das UFs da mesma semana (como a gold nacional). */
function linhaBrasil(base, linhasUf, populacao) {
	const soma = Object.fromEntries(CONTAGENS.map((c) => [c, linhasUf.reduce((t, l) => t + l[c], 0)]));
	return {
		...base,
		...soma,
		population: populacao,
		population_year: base.epi_year,
		incidence: (soma.probable_cases / populacao) * 100_000,
		gold_generated_at: GERADO_EM,
	};
}

export function gerarFixtures() {
	const uf = [];
	const brasil = [];
	const popBrasil = Object.values(UFS).reduce((a, b) => a + b, 0);
	for (const s of semanas()) {
		const daSemana = Object.entries(UFS).map(([sigla, pop]) =>
			linhaUf({ uf: sigla, ...s }, casos(sigla, s.epi_year, s.epi_week), pop),
		);
		uf.push(...daSemana);
		brasil.push(linhaBrasil({ ...s }, daSemana, popBrasil));
	}
	return { uf, brasil };
}
