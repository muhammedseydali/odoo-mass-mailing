# -*- coding: utf-8 -*-
from odoo import models, fields, api

class MailingBatchWizard(models.TransientModel):
    _name = 'mailing.batch.wizard'
    _description = 'Configuration for Batch Sending'

    mailing_id = fields.Many2one('mailing.mailing', string="Mailing", required=True)
    
    # Defaults taken from the mailing if available
    batch_size = fields.Integer(string="Batch Size", default=50, required=True)
    batch_interval = fields.Integer(string="Batch Interval", default=1, required=True)
    batch_interval_type = fields.Selection([
        ('minutes', 'Minutes'),
        ('hours', 'Hours'),
        ('days', 'Days')
    ], string="Interval Type", default='minutes', required=True)
    
    schedule_date = fields.Datetime(string="Schedule Date", help="If set, sending will start at this time. If empty, starts immediately.")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get('active_id'):
            mailing = self.env['mailing.mailing'].browse(self.env.context['active_id'])
            res['mailing_id'] = mailing.id
            res['batch_size'] = mailing.batch_size if mailing.batch_size > 0 else 50
            res['batch_interval'] = mailing.batch_interval if mailing.batch_interval > 0 else 1
            res['batch_interval_type'] = mailing.batch_interval_type or 'minutes'
        return res

    def action_apply_batch(self):
        """Apply settings and triggering sending/scheduling."""
        self.ensure_one()
        mailing = self.mailing_id
        
        # 1. Update Mailing Configuration
        mailing.write({
            'use_batch_sending': True,
            'batch_size': self.batch_size,
            'batch_interval': self.batch_interval,
            'batch_interval_type': self.batch_interval_type,
        })
        
        # 2. Handle Scheduling
        if self.schedule_date:
            # Set schedule date and use standard schedule action
            mailing.write({'schedule_date': self.schedule_date})
            return mailing.action_schedule()
        else:
            # Send immediately (which triggers the batch logic we wrote in models/mailing_mailing.py)
            return mailing.action_send_mail()
