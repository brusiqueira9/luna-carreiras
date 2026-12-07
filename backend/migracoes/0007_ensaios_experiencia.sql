-- Dados de homologação separados de decisões profissionais; nada é apagado.
CREATE TABLE IF NOT EXISTS ensaios_experiencia (
    id uuid PRIMARY KEY,
    oportunidade_id uuid NOT NULL REFERENCES oportunidades(id),
    curadoria text NOT NULL DEFAULT 'nova' CHECK(curadoria IN ('nova','priorizada','revisar','arquivada')),
    material_revisado boolean NOT NULL DEFAULT false,
    criado_em timestamptz NOT NULL DEFAULT now(),
    atualizado_em timestamptz NOT NULL DEFAULT now()
);
