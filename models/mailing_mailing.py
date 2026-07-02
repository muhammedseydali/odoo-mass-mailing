from odoo import models, fields, api, _
from odoo.exceptions import UserError
import datetime
import logging

_logger = logging.getLogger(__name__)


class MailingMailing(models.Model):
    _inherit = 'mailing.mailing'

    # -------------------------------------------------------------------------
    # Batch Sending Fields
    # -------------------------------------------------------------------------
    use_batch_sending = fields.Boolean(string="Use Batch Sending", default=False)
    batch_size = fields.Integer(string="Batch Size", default=50, help="Number of emails to send per batch.")
    batch_interval = fields.Integer(string="Batch Interval", default=1, help="Time interval between batches.")
    batch_interval_type = fields.Selection([
        ('minutes', 'Minutes'),
        ('hours', 'Hours'),
        ('days', 'Days')
    ], string="Interval Type", default='minutes')
    
    scheduler_id = fields.Many2one('mailing.scheduler', string='Origin Scheduler', readonly=True)

    def _get_batch_delta(self):
        """Calculate the timedelta for the batch interval."""
        self.ensure_one()
        if self.batch_interval_type == 'minutes':
            return datetime.timedelta(minutes=self.batch_interval)
        elif self.batch_interval_type == 'hours':
            return datetime.timedelta(hours=self.batch_interval)
        elif self.batch_interval_type == 'days':
            return datetime.timedelta(days=self.batch_interval)
        return datetime.timedelta(minutes=1)

    def action_launch_batch(self):
        """Open the batch wizard to configure and launch."""
        self.ensure_one()
        return {
            'name': _('Configure Batch Sending'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'mailing.batch.wizard',
            'target': 'new',
            'context': {'default_mailing_id': self.id, 'active_id': self.id},
        }

    def _action_send_mail(self, res_ids=None):
        """Override internal method to handle batch sending logic."""
        self.ensure_one()
        
        # If batching is NOT enabled, behave standard
        if not self.use_batch_sending:
            return super()._action_send_mail(res_ids=res_ids)



        # Standard logic to identify emails to process (mimicking standard _action_send_mail)
        # Standard implementation of _action_send_mail usually iterates over the mailing and sends via mail server.
        # But we want to intercept BEFORE delivery if possible, or SPLIT delivery.
        
        # If res_ids is passed, usually means specific mails are targeted.
        # If res_ids is None, usually means "ALL appropriate output mails in this mailing".
        
        if res_ids:
            mails = self.env['mail.mail'].browse(res_ids)
        else:
            mails = self.env['mail.mail'].search([
                ('mailing_id', '=', self.id),
                ('state', 'in', ['outgoing', 'exception']),
                ('scheduled_date', '=', False) # Ignore already scheduled ones
            ], order='id asc')

        if not mails:
            return super()._action_send_mail(res_ids=res_ids)

        batch_size = self.batch_size
        if batch_size <= 0:
            batch_size = 50

        # Don't send any immediately. Schedule ALL in batches.
        # This ensures the first batch also respects the schedule (or "now") and is picked up by cron.
        
        delta = self._get_batch_delta()
        
        # Start scheduling from:
        # 1. The mailing's scheduled_date (if set and in future)
        # 2. OR "now"
        current_schedule = self.schedule_date if self.schedule_date else fields.Datetime.now()
        
        _logger.info(f"Batch Scheduling: Scheduling {len(mails)} emails starting at {current_schedule}")

        def chunked(iterable, n):
            return (iterable[i:i + n] for i in range(0, len(iterable), n))

        # We schedule batches
        try:
            for batch in chunked(mails, batch_size):
                # batch is a recordset slice
                batch.write({'scheduled_date': current_schedule})
                current_schedule += delta
        except Exception as e:
            _logger.exception("Failed to schedule batch emails in mass_mailing_advanced")
            # We re-raise to ensure the transaction is potentially rolled back or handled by Odoo's job runner,
            # BUT logging it here ensures we know exactly where it failed.
            raise e

        return
