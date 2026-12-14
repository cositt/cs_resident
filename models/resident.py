from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import datetime


class Resident(models.Model):
    _name = 'cs.resident'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Residente'

    # INFORMACIÓN BÁSICA
    name = fields.Char(string='Nombre Completo', required=True, tracking=True)
    dni = fields.Char(string='DNI/NIF', required=True, tracking=True)
    fecha_nacimiento = fields.Date(string='Fecha de Nacimiento', required=True, tracking=True)
    sexo = fields.Selection(
        [('hombre', 'Hombre'), ('mujer', 'Mujer')], string='Sexo', tracking=True,
        help='Se usa para el tratamiento («D.» / «Dña.») en los informes.')
    edad = fields.Integer(string='Edad', compute='_compute_edad', store=False)
    phone = fields.Char(string='Teléfono')
    active = fields.Boolean(string='Activo', default=True, tracking=True)
    
    # CONTACTO VINCULADO
    partner_id = fields.Many2one(
        'res.partner',
        string='Contacto (Paciente)',
        tracking=True,
        help='Contacto vinculado como paciente'
    )
    
    # UBICACIÓN DEL RESIDENTE
    residence_id = fields.Many2one(
        'cs.residence',
        string='Residencia',
        tracking=True,
        help='Residencia donde se ubica el residente'
    )
    room_id = fields.Many2one(
        'cs.room',
        string='Habitación',
        tracking=True,
        help='Habitación asignada al residente'
    )
    
    # TRABAJADORES ASIGNADOS
    worker_ids = fields.Many2many(
        'cs.worker',
        'cs_worker_resident_rel',
        'resident_id',
        'worker_id',
        string='Trabajadores Asignados',
        tracking=True,
        help='Trabajadores/Profesionales asignados a este residente'
    )
    
    # ESTADO Y SALDO
    state = fields.Selection(
        [
            ('activo', 'Activo'),
            ('pausado', 'Pausado'),
            ('alta', 'Alta'),
            ('baja', 'Baja')
        ],
        string='Estado',
        default='activo',
        tracking=True
    )
    
    # WALLET Y DATOS ECONÓMICOS
    wallet_id = fields.Many2one(
        'patient.wallet.account',
        string='Cartera del Paciente',
        compute='_compute_wallet_id',
        store=False,
        help='Cartera del paciente vinculada'
    )
    tiene_wallet = fields.Boolean(
        string='¿Tiene Cartera?',
        compute='_compute_tiene_wallet',
        store=False
    )
    saldo = fields.Monetary(
        string='Saldo (€)',
        compute='_compute_saldo',
        store=False,
        currency_field='currency_id',
        help='Saldo actual de la cartera'
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Moneda',
        default=lambda self: self.env.company.currency_id
    )
    
    weight_kg = fields.Float(string='Peso (kg)', digits=(5, 1))
    height_cm = fields.Float(string='Altura (cm)', digits=(5, 1))

    notas = fields.Text(string='Notas')

    # CONDICIONES DEL CONTRATO (se imprimen en los documentos del paciente)
    precio_mensual = fields.Monetary(
        string='Precio mensual', currency_field='currency_id', tracking=True,
    )
    dia_cobro = fields.Integer(string='Día de cobro', tracking=True)
    banco = fields.Char(string='Banco', tracking=True)
    fecha_salida_prevista = fields.Date(string='Fecha de salida prevista', tracking=True)
    otro_alcance = fields.Text(string='Otro alcance del servicio')
    contact_ids = fields.One2many(
        'cs.resident.contact', 'resident_id', string='Personas del contrato',
    )

    # PERIODOS DE TRATAMIENTO
    stay_ids = fields.One2many(
        'cs.resident.stay',
        'resident_id',
        string='Periodos de Tratamiento',
    )
    current_stay_id = fields.Many2one(
        'cs.resident.stay',
        string='Periodo Actual',
        compute='_compute_current_stay',
        store=True,
    )
    current_stay_tipo = fields.Selection(
        related='current_stay_id.tipo',
        string='Modalidad Actual',
        store=True,
    )

    @api.depends('stay_ids.fecha_fin', 'stay_ids.fecha_inicio')
    def _compute_current_stay(self):
        """El periodo actual es el más reciente sin fecha de fin (abierto)."""
        for residente in self:
            abiertos = residente.stay_ids.filtered(lambda s: not s.fecha_fin)
            residente.current_stay_id = abiertos[:1]

    @api.depends('fecha_nacimiento')
    def _compute_edad(self):
        """Calcula la edad automáticamente"""
        for residente in self:
            if residente.fecha_nacimiento:
                hoy = datetime.now().date()
                residente.edad = hoy.year - residente.fecha_nacimiento.year
                if (hoy.month, hoy.day) < (residente.fecha_nacimiento.month, residente.fecha_nacimiento.day):
                    residente.edad -= 1
            else:
                residente.edad = 0

    @api.depends('partner_id')
    def _compute_wallet_id(self):
        """Obtiene la cartera del paciente si existe"""
        for residente in self:
            if residente.partner_id:
                wallet = self.env['patient.wallet.account'].search([
                    ('patient_id', '=', residente.partner_id.id),
                    ('active', '=', True)
                ], limit=1)
                residente.wallet_id = wallet.id if wallet else False
            else:
                residente.wallet_id = False

    @api.depends('wallet_id')
    def _compute_tiene_wallet(self):
        """Verifica si el residente tiene wallet"""
        for residente in self:
            residente.tiene_wallet = bool(residente.wallet_id)

    @api.depends('wallet_id')
    def _compute_saldo(self):
        """Obtiene el saldo de la wallet si existe"""
        for residente in self:
            if residente.wallet_id:
                residente.saldo = residente.wallet_id.balance
            else:
                residente.saldo = 0.0

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        """Al seleccionar un contacto, auto-completa los datos"""
        if self.partner_id:
            self.name = self.partner_id.name
            self.phone = self.partner_id.phone or ''
            # Buscar DNI/NIF en el campo vat (que es el NIF en Odoo)
            if self.partner_id.vat:
                self.dni = self.partner_id.vat
            elif self.partner_id.ref:
                self.dni = self.partner_id.ref
            # Asegurarse que tiene etiqueta Paciente
            category = self.env['res.partner.category'].search([('name', '=', 'Paciente')])
            if not category:
                category = self.env['res.partner.category'].create({'name': 'Paciente'})
            if category not in self.partner_id.category_id:
                self.partner_id.category_id = [(4, category.id)]

    @api.constrains('dia_cobro')
    def _check_dia_cobro(self):
        for rec in self:
            if rec.dia_cobro and not 1 <= rec.dia_cobro <= 31:
                raise ValidationError(_('El día de cobro debe estar entre 1 y 31.'))

    @api.constrains('dni')
    def _check_resident_dni_unique(self):
        for rec in self:
            if not rec.dni:
                continue
            dup = self.search_count([('dni', '=', rec.dni), ('id', '!=', rec.id)])
            if dup:
                raise ValidationError(_('El DNI/NIF del residente debe ser único.'))

    @api.model_create_multi
    def create(self, vals_list):
        """Al crear residente, crea o vincula un contacto con etiqueta Paciente"""
        for vals in vals_list:
            # Si no hay partner_id, crear uno automáticamente
            if not vals.get('partner_id'):
                # Obtener o crear la categoría "Paciente"
                category = self.env['res.partner.category'].search([('name', '=', 'Paciente')])
                if not category:
                    category = self.env['res.partner.category'].create({'name': 'Paciente'})

                # Crear contacto con la etiqueta Paciente
                partner = self.env['res.partner'].create({
                    'name': vals.get('name', 'Sin nombre'),
                    'vat': vals.get('dni', ''),  # Usar vat para DNI/NIF
                    'phone': vals.get('phone', ''),
                    'category_id': [(6, 0, [category.id])],  # Asignar categoría Paciente
                })
                vals['partner_id'] = partner.id

        residentes = super().create(vals_list)
        for residente in residentes:
            if residente.room_id:
                self.env['cs.resident.stay'].create({
                    'resident_id': residente.id,
                    'residence_id': residente.residence_id.id,
                    'room_id': residente.room_id.id,
                })
        return residentes

    def _sync_stay_with_state(self, previous_state):
        """Discharge closes the open period; a readmission (back to active) opens a new one in the
        room the resident still has. Pausing leaves the period as it is."""
        Stay = self.env['cs.resident.stay']
        today = fields.Date.context_today(self)
        for residente in self:
            before = previous_state.get(residente.id)
            if before is None or before == residente.state:
                continue
            if residente.state in ('alta', 'baja'):
                Stay.search([
                    ('resident_id', '=', residente.id), ('fecha_fin', '=', False),
                ]).write({'fecha_fin': today})
            elif residente.state == 'activo' and before in ('alta', 'baja') and residente.room_id \
                    and not residente.current_stay_id:
                Stay.create({
                    'resident_id': residente.id,
                    'residence_id': residente.residence_id.id,
                    'room_id': residente.room_id.id,
                    'fecha_inicio': today,
                })

    def write(self, vals):
        """Al cambiar la habitación/residencia, registra el movimiento en cs.resident.stay"""
        residentes_con_cambio = self.env['cs.resident']
        if 'room_id' in vals or 'residence_id' in vals:
            residentes_con_cambio = self.filtered(
                lambda r: r.room_id.id != vals.get('room_id', r.room_id.id)
                or r.residence_id.id != vals.get('residence_id', r.residence_id.id)
            )
        previous_state = {r.id: r.state for r in self} if 'state' in vals else {}
        result = super().write(vals)
        self._sync_stay_with_state(previous_state)
        for residente in residentes_con_cambio:
            if residente.room_id:
                self.env['cs.resident.stay'].create({
                    'resident_id': residente.id,
                    'residence_id': residente.residence_id.id,
                    'room_id': residente.room_id.id,
                })
            else:
                self.env['cs.resident.stay'].search([
                    ('resident_id', '=', residente.id),
                    ('fecha_fin', '=', False),
                ]).write({'fecha_fin': fields.Date.context_today(residente)})
        return result
