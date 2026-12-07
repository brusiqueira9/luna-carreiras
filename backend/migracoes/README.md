# Migrações PostgreSQL da Luna Carreiras

As migrações são progressivas e não devem executar `DROP` destrutivo em produção.
Em caso de rollback, restaurar uma cópia validada em ambiente isolado ou usar uma
migração corretiva.

Ordem atual:

1. `0001_fontes_e_proveniencia.sql`
2. `0002_dominio_profissional.sql`
3. `0003_operacao_e_auditoria.sql`
4. `0004_indices_e_restricoes.sql`
5. `0005_nonces_e_idempotencia.sql`
