from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install', 'cs_resident')
class TestWorkerUser(TransactionCase):
    """Ronda Salud (Nacho, 3-12-2026): link the worker with the user who works with the
    calendar, and tell psychiatry apart from general medicine."""

    def test_worker_can_be_linked_to_a_user(self):
        user = new_test_user(self.env, login='psico_trabajador', name='Psicóloga Enlazada')
        worker = self.env['cs.worker'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Psicóloga Enlazada'}).id,
            'job_title': 'psicólogo',
            'user_id': user.id,
        })
        self.assertEqual(worker.user_id, user)

    def test_user_must_be_internal(self):
        portal = new_test_user(self.env, login='portal_trab', name='Portal', groups='base.group_portal')
        domain = list(self.env['cs.worker']._fields['user_id'].domain)
        self.assertFalse(self.env['res.users'].search(domain + [('id', '=', portal.id)]))

    def test_psychiatrist_is_a_job_title(self):
        titles = dict(self.env['cs.worker']._fields['job_title'].selection)
        self.assertEqual(titles.get('psiquiatra'), 'Psiquiatra')
        worker = self.env['cs.worker'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Dr. Psiquiatra Test'}).id,
            'job_title': 'psiquiatra',
        })
        self.assertEqual(worker.job_title, 'psiquiatra')

    def test_worker_form_and_filter_show_the_new_data(self):
        form = self.env['cs.worker'].get_view(view_type='form')['arch']
        self.assertIn('user_id', form)
        search = self.env['cs.worker'].get_view(view_type='search')['arch']
        self.assertIn('filter_psiquiatras', search)
