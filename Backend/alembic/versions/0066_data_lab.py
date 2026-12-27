"""data analysis lab: lab_* tables (files, sheets, blocks, facts). Touches no existing table.

Revision ID: 0066_data_lab
Revises: 0065_de_vendor_ledger_date
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0066_data_lab"
down_revision: Union[str, None] = "0065_de_vendor_ledger_date"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('lab_companies',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('name_norm', sa.String(length=255), nullable=False),
    sa.Column('aliases', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name_norm')
    )
    op.create_table('lab_projects',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('name', sa.String(length=500), nullable=False),
    sa.Column('name_norm', sa.String(length=500), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'name_norm', name='uq_lab_projects_company_name')
    )
    op.create_index(op.f('ix_lab_projects_company_id'), 'lab_projects', ['company_id'], unique=False)
    op.create_table('lab_files',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('filename', sa.String(length=500), nullable=False),
    sa.Column('stored_path', sa.String(length=1000), nullable=False),
    sa.Column('content_hash', sa.String(length=64), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('vr_report_file_id', sa.UUID(), nullable=True),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('company_locked', sa.Boolean(), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('period_locked', sa.Boolean(), nullable=False),
    sa.Column('fallback_start', sa.Date(), nullable=True),
    sa.Column('fallback_end', sa.Date(), nullable=True),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('stats', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('extractor_version', sa.String(length=20), nullable=True),
    sa.Column('uploaded_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['vr_report_file_id'], ['vr_report_files.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('content_hash')
    )
    op.create_index(op.f('ix_lab_files_company_id'), 'lab_files', ['company_id'], unique=False)
    op.create_index(op.f('ix_lab_files_period_start'), 'lab_files', ['period_start'], unique=False)
    op.create_index(op.f('ix_lab_files_vr_report_file_id'), 'lab_files', ['vr_report_file_id'], unique=False)
    op.create_table('lab_sheets',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('sheet_index', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=500), nullable=False),
    sa.Column('visibility', sa.String(length=20), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('n_rows', sa.Integer(), nullable=False),
    sa.Column('n_cols', sa.Integer(), nullable=False),
    sa.Column('truncated', sa.Boolean(), nullable=False),
    sa.Column('grid', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('hidden_rows', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('coverage', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('reconciliation', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('meta', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('warnings', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['file_id'], ['lab_files.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['lab_projects.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('file_id', 'sheet_index', name='uq_lab_sheets_file_index')
    )
    op.create_index(op.f('ix_lab_sheets_file_id'), 'lab_sheets', ['file_id'], unique=False)
    op.create_index(op.f('ix_lab_sheets_project_id'), 'lab_sheets', ['project_id'], unique=False)
    op.create_table('lab_blocks',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('sheet_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('r0', sa.Integer(), nullable=False),
    sa.Column('c0', sa.Integer(), nullable=False),
    sa.Column('r1', sa.Integer(), nullable=False),
    sa.Column('c1', sa.Integer(), nullable=False),
    sa.Column('fingerprint', sa.String(length=20), nullable=True),
    sa.Column('note', sa.String(length=500), nullable=True),
    sa.Column('check_status', sa.String(length=20), nullable=False),
    sa.Column('declared_total', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('computed_total', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.ForeignKeyConstraint(['sheet_id'], ['lab_sheets.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lab_blocks_fingerprint'), 'lab_blocks', ['fingerprint'], unique=False)
    op.create_index(op.f('ix_lab_blocks_sheet_id'), 'lab_blocks', ['sheet_id'], unique=False)
    op.create_table('lab_contractor_costs',
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('sheet_id', sa.Uuid(), nullable=False),
    sa.Column('block_id', sa.Uuid(), nullable=True),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('level', sa.String(length=10), nullable=False),
    sa.Column('category', sa.String(length=20), nullable=False),
    sa.Column('contractor', sa.String(length=500), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('group_title', sa.String(length=500), nullable=True),
    sa.Column('location', sa.String(length=500), nullable=True),
    sa.Column('machine_family', sa.String(length=30), nullable=True),
    sa.Column('machine_count', sa.Integer(), nullable=True),
    sa.Column('quantity', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('unit_rate', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('amount', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('row_no', sa.Integer(), nullable=False),
    sa.Column('col_from', sa.Integer(), nullable=False),
    sa.Column('col_to', sa.Integer(), nullable=False),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('flags', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['lab_blocks.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['file_id'], ['lab_files.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['lab_projects.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['sheet_id'], ['lab_sheets.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lab_contractor_costs_block_id'), 'lab_contractor_costs', ['block_id'], unique=False)
    op.create_index(op.f('ix_lab_contractor_costs_company_id'), 'lab_contractor_costs', ['company_id'], unique=False)
    op.create_index(op.f('ix_lab_contractor_costs_file_id'), 'lab_contractor_costs', ['file_id'], unique=False)
    op.create_index(op.f('ix_lab_contractor_costs_project_id'), 'lab_contractor_costs', ['project_id'], unique=False)
    op.create_index('ix_lab_contractor_costs_project_period', 'lab_contractor_costs', ['project_id', 'period_start'], unique=False)
    op.create_index(op.f('ix_lab_contractor_costs_sheet_id'), 'lab_contractor_costs', ['sheet_id'], unique=False)
    op.create_table('lab_cost_items',
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('sheet_id', sa.Uuid(), nullable=False),
    sa.Column('block_id', sa.Uuid(), nullable=True),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('unit', sa.String(length=100), nullable=True),
    sa.Column('quantity', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('unit_price', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('amount', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('row_no', sa.Integer(), nullable=False),
    sa.Column('col_from', sa.Integer(), nullable=False),
    sa.Column('col_to', sa.Integer(), nullable=False),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('flags', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['lab_blocks.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['file_id'], ['lab_files.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['lab_projects.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['sheet_id'], ['lab_sheets.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lab_cost_items_block_id'), 'lab_cost_items', ['block_id'], unique=False)
    op.create_index(op.f('ix_lab_cost_items_company_id'), 'lab_cost_items', ['company_id'], unique=False)
    op.create_index(op.f('ix_lab_cost_items_file_id'), 'lab_cost_items', ['file_id'], unique=False)
    op.create_index(op.f('ix_lab_cost_items_project_id'), 'lab_cost_items', ['project_id'], unique=False)
    op.create_index('ix_lab_cost_items_project_period', 'lab_cost_items', ['project_id', 'period_start'], unique=False)
    op.create_index(op.f('ix_lab_cost_items_sheet_id'), 'lab_cost_items', ['sheet_id'], unique=False)
    op.create_table('lab_evm_facts',
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('sheet_id', sa.Uuid(), nullable=False),
    sa.Column('block_id', sa.Uuid(), nullable=True),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('project', sa.Text(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('contract_amount', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('duration_months', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('avg_monthly', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('planned_pct', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('actual_pct', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('t', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('bcws', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('pv', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('ev', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('ev_net', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('ac', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('cpi', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('spi', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('row_no', sa.Integer(), nullable=False),
    sa.Column('col_from', sa.Integer(), nullable=False),
    sa.Column('col_to', sa.Integer(), nullable=False),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('flags', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['lab_blocks.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['file_id'], ['lab_files.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['lab_projects.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['sheet_id'], ['lab_sheets.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lab_evm_facts_block_id'), 'lab_evm_facts', ['block_id'], unique=False)
    op.create_index(op.f('ix_lab_evm_facts_company_id'), 'lab_evm_facts', ['company_id'], unique=False)
    op.create_index(op.f('ix_lab_evm_facts_file_id'), 'lab_evm_facts', ['file_id'], unique=False)
    op.create_index(op.f('ix_lab_evm_facts_project_id'), 'lab_evm_facts', ['project_id'], unique=False)
    op.create_index('ix_lab_evm_facts_project_period', 'lab_evm_facts', ['project_id', 'period_start'], unique=False)
    op.create_index(op.f('ix_lab_evm_facts_sheet_id'), 'lab_evm_facts', ['sheet_id'], unique=False)
    op.create_table('lab_income_lines',
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('sheet_id', sa.Uuid(), nullable=False),
    sa.Column('block_id', sa.Uuid(), nullable=True),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('code', sa.String(length=100), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('unit', sa.String(length=100), nullable=True),
    sa.Column('chapter', sa.String(length=100), nullable=True),
    sa.Column('quantity', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('unit_rate', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('amount', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('amount_factored', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('chapter_amount', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('adjustment', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('breakage_factor', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('overhead_factor', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('regional_factor', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('proposed_factor', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('index_base', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('index_work', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('adjustment_factor', sa.Numeric(precision=28, scale=8), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('row_no', sa.Integer(), nullable=False),
    sa.Column('col_from', sa.Integer(), nullable=False),
    sa.Column('col_to', sa.Integer(), nullable=False),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('flags', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['lab_blocks.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['file_id'], ['lab_files.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['lab_projects.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['sheet_id'], ['lab_sheets.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lab_income_lines_block_id'), 'lab_income_lines', ['block_id'], unique=False)
    op.create_index(op.f('ix_lab_income_lines_company_id'), 'lab_income_lines', ['company_id'], unique=False)
    op.create_index(op.f('ix_lab_income_lines_file_id'), 'lab_income_lines', ['file_id'], unique=False)
    op.create_index(op.f('ix_lab_income_lines_project_id'), 'lab_income_lines', ['project_id'], unique=False)
    op.create_index('ix_lab_income_lines_project_period', 'lab_income_lines', ['project_id', 'period_start'], unique=False)
    op.create_index(op.f('ix_lab_income_lines_sheet_id'), 'lab_income_lines', ['sheet_id'], unique=False)
    op.create_table('lab_machine_usage',
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('sheet_id', sa.Uuid(), nullable=False),
    sa.Column('block_id', sa.Uuid(), nullable=True),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('name', sa.String(length=500), nullable=False),
    sa.Column('code', sa.String(length=100), nullable=True),
    sa.Column('family', sa.String(length=30), nullable=False),
    sa.Column('active', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('ready', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('broken', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('no_driver', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('no_fuel', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('weather', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('commute', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('total_hours', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('work_volume', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('paid_hours', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('unit_rate', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('cost', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('row_no', sa.Integer(), nullable=False),
    sa.Column('col_from', sa.Integer(), nullable=False),
    sa.Column('col_to', sa.Integer(), nullable=False),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('flags', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['lab_blocks.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['file_id'], ['lab_files.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['lab_projects.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['sheet_id'], ['lab_sheets.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lab_machine_usage_block_id'), 'lab_machine_usage', ['block_id'], unique=False)
    op.create_index(op.f('ix_lab_machine_usage_company_id'), 'lab_machine_usage', ['company_id'], unique=False)
    op.create_index(op.f('ix_lab_machine_usage_file_id'), 'lab_machine_usage', ['file_id'], unique=False)
    op.create_index(op.f('ix_lab_machine_usage_project_id'), 'lab_machine_usage', ['project_id'], unique=False)
    op.create_index('ix_lab_machine_usage_project_period', 'lab_machine_usage', ['project_id', 'period_start'], unique=False)
    op.create_index(op.f('ix_lab_machine_usage_sheet_id'), 'lab_machine_usage', ['sheet_id'], unique=False)
    op.create_table('lab_reference_rates',
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('sheet_id', sa.Uuid(), nullable=False),
    sa.Column('block_id', sa.Uuid(), nullable=True),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('subject', sa.Text(), nullable=True),
    sa.Column('unit', sa.String(length=100), nullable=True),
    sa.Column('amount', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('row_no', sa.Integer(), nullable=False),
    sa.Column('col_from', sa.Integer(), nullable=False),
    sa.Column('col_to', sa.Integer(), nullable=False),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('flags', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['lab_blocks.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['file_id'], ['lab_files.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['lab_projects.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['sheet_id'], ['lab_sheets.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lab_reference_rates_block_id'), 'lab_reference_rates', ['block_id'], unique=False)
    op.create_index(op.f('ix_lab_reference_rates_company_id'), 'lab_reference_rates', ['company_id'], unique=False)
    op.create_index(op.f('ix_lab_reference_rates_file_id'), 'lab_reference_rates', ['file_id'], unique=False)
    op.create_index(op.f('ix_lab_reference_rates_project_id'), 'lab_reference_rates', ['project_id'], unique=False)
    op.create_index('ix_lab_reference_rates_project_period', 'lab_reference_rates', ['project_id', 'period_start'], unique=False)
    op.create_index(op.f('ix_lab_reference_rates_sheet_id'), 'lab_reference_rates', ['sheet_id'], unique=False)
    op.create_table('lab_sheet_totals',
    sa.Column('file_id', sa.Uuid(), nullable=False),
    sa.Column('sheet_id', sa.Uuid(), nullable=False),
    sa.Column('block_id', sa.Uuid(), nullable=True),
    sa.Column('company_id', sa.Uuid(), nullable=True),
    sa.Column('project_id', sa.Uuid(), nullable=True),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('label', sa.Text(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=28, scale=4), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('row_no', sa.Integer(), nullable=False),
    sa.Column('col_from', sa.Integer(), nullable=False),
    sa.Column('col_to', sa.Integer(), nullable=False),
    sa.Column('basis', sa.String(length=10), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=True),
    sa.Column('period_end', sa.Date(), nullable=True),
    sa.Column('flags', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['block_id'], ['lab_blocks.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['lab_companies.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['file_id'], ['lab_files.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['lab_projects.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['sheet_id'], ['lab_sheets.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_lab_sheet_totals_block_id'), 'lab_sheet_totals', ['block_id'], unique=False)
    op.create_index(op.f('ix_lab_sheet_totals_company_id'), 'lab_sheet_totals', ['company_id'], unique=False)
    op.create_index(op.f('ix_lab_sheet_totals_file_id'), 'lab_sheet_totals', ['file_id'], unique=False)
    op.create_index(op.f('ix_lab_sheet_totals_kind'), 'lab_sheet_totals', ['kind'], unique=False)
    op.create_index(op.f('ix_lab_sheet_totals_project_id'), 'lab_sheet_totals', ['project_id'], unique=False)
    op.create_index('ix_lab_sheet_totals_project_period', 'lab_sheet_totals', ['project_id', 'period_start'], unique=False)
    op.create_index(op.f('ix_lab_sheet_totals_sheet_id'), 'lab_sheet_totals', ['sheet_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_lab_sheet_totals_sheet_id'), table_name='lab_sheet_totals')
    op.drop_index('ix_lab_sheet_totals_project_period', table_name='lab_sheet_totals')
    op.drop_index(op.f('ix_lab_sheet_totals_project_id'), table_name='lab_sheet_totals')
    op.drop_index(op.f('ix_lab_sheet_totals_kind'), table_name='lab_sheet_totals')
    op.drop_index(op.f('ix_lab_sheet_totals_file_id'), table_name='lab_sheet_totals')
    op.drop_index(op.f('ix_lab_sheet_totals_company_id'), table_name='lab_sheet_totals')
    op.drop_index(op.f('ix_lab_sheet_totals_block_id'), table_name='lab_sheet_totals')
    op.drop_table('lab_sheet_totals')
    op.drop_index(op.f('ix_lab_reference_rates_sheet_id'), table_name='lab_reference_rates')
    op.drop_index('ix_lab_reference_rates_project_period', table_name='lab_reference_rates')
    op.drop_index(op.f('ix_lab_reference_rates_project_id'), table_name='lab_reference_rates')
    op.drop_index(op.f('ix_lab_reference_rates_file_id'), table_name='lab_reference_rates')
    op.drop_index(op.f('ix_lab_reference_rates_company_id'), table_name='lab_reference_rates')
    op.drop_index(op.f('ix_lab_reference_rates_block_id'), table_name='lab_reference_rates')
    op.drop_table('lab_reference_rates')
    op.drop_index(op.f('ix_lab_machine_usage_sheet_id'), table_name='lab_machine_usage')
    op.drop_index('ix_lab_machine_usage_project_period', table_name='lab_machine_usage')
    op.drop_index(op.f('ix_lab_machine_usage_project_id'), table_name='lab_machine_usage')
    op.drop_index(op.f('ix_lab_machine_usage_file_id'), table_name='lab_machine_usage')
    op.drop_index(op.f('ix_lab_machine_usage_company_id'), table_name='lab_machine_usage')
    op.drop_index(op.f('ix_lab_machine_usage_block_id'), table_name='lab_machine_usage')
    op.drop_table('lab_machine_usage')
    op.drop_index(op.f('ix_lab_income_lines_sheet_id'), table_name='lab_income_lines')
    op.drop_index('ix_lab_income_lines_project_period', table_name='lab_income_lines')
    op.drop_index(op.f('ix_lab_income_lines_project_id'), table_name='lab_income_lines')
    op.drop_index(op.f('ix_lab_income_lines_file_id'), table_name='lab_income_lines')
    op.drop_index(op.f('ix_lab_income_lines_company_id'), table_name='lab_income_lines')
    op.drop_index(op.f('ix_lab_income_lines_block_id'), table_name='lab_income_lines')
    op.drop_table('lab_income_lines')
    op.drop_index(op.f('ix_lab_evm_facts_sheet_id'), table_name='lab_evm_facts')
    op.drop_index('ix_lab_evm_facts_project_period', table_name='lab_evm_facts')
    op.drop_index(op.f('ix_lab_evm_facts_project_id'), table_name='lab_evm_facts')
    op.drop_index(op.f('ix_lab_evm_facts_file_id'), table_name='lab_evm_facts')
    op.drop_index(op.f('ix_lab_evm_facts_company_id'), table_name='lab_evm_facts')
    op.drop_index(op.f('ix_lab_evm_facts_block_id'), table_name='lab_evm_facts')
    op.drop_table('lab_evm_facts')
    op.drop_index(op.f('ix_lab_cost_items_sheet_id'), table_name='lab_cost_items')
    op.drop_index('ix_lab_cost_items_project_period', table_name='lab_cost_items')
    op.drop_index(op.f('ix_lab_cost_items_project_id'), table_name='lab_cost_items')
    op.drop_index(op.f('ix_lab_cost_items_file_id'), table_name='lab_cost_items')
    op.drop_index(op.f('ix_lab_cost_items_company_id'), table_name='lab_cost_items')
    op.drop_index(op.f('ix_lab_cost_items_block_id'), table_name='lab_cost_items')
    op.drop_table('lab_cost_items')
    op.drop_index(op.f('ix_lab_contractor_costs_sheet_id'), table_name='lab_contractor_costs')
    op.drop_index('ix_lab_contractor_costs_project_period', table_name='lab_contractor_costs')
    op.drop_index(op.f('ix_lab_contractor_costs_project_id'), table_name='lab_contractor_costs')
    op.drop_index(op.f('ix_lab_contractor_costs_file_id'), table_name='lab_contractor_costs')
    op.drop_index(op.f('ix_lab_contractor_costs_company_id'), table_name='lab_contractor_costs')
    op.drop_index(op.f('ix_lab_contractor_costs_block_id'), table_name='lab_contractor_costs')
    op.drop_table('lab_contractor_costs')
    op.drop_index(op.f('ix_lab_blocks_sheet_id'), table_name='lab_blocks')
    op.drop_index(op.f('ix_lab_blocks_fingerprint'), table_name='lab_blocks')
    op.drop_table('lab_blocks')
    op.drop_index(op.f('ix_lab_sheets_project_id'), table_name='lab_sheets')
    op.drop_index(op.f('ix_lab_sheets_file_id'), table_name='lab_sheets')
    op.drop_table('lab_sheets')
    op.drop_index(op.f('ix_lab_files_vr_report_file_id'), table_name='lab_files')
    op.drop_index(op.f('ix_lab_files_period_start'), table_name='lab_files')
    op.drop_index(op.f('ix_lab_files_company_id'), table_name='lab_files')
    op.drop_table('lab_files')
    op.drop_index(op.f('ix_lab_projects_company_id'), table_name='lab_projects')
    op.drop_table('lab_projects')
    op.drop_table('lab_companies')
