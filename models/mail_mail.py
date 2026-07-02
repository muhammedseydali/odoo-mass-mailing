# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import AccessError
import logging

class MailMail(models.Model):
    _inherit = 'mail.mail'

    @api.model_create_multi
    def create(self, vals_list):
        # Intercept creation to force scheduled_date if we are in batch mode
        if self.env.context.get('batch_sending_active') and self.env.context.get('default_scheduled_date'):
            scheduled_date = self.env.context.get('default_scheduled_date')
            for vals in vals_list:
                vals['scheduled_date'] = scheduled_date
                vals['state'] = 'outgoing' # Force outgoing, not sent
                vals['auto_delete'] = False # Ensure mail persists so we can track it and it isn't deleted if logic considers it 'sent'
        return super(MailMail, self).create(vals_list)

    def send(self, auto_commit=False, raise_exception=False, **kwargs):
        # Intercept send() to Prevent immediate sending if we are in batch mode
        if self.env.context.get('batch_sending_active'):
             return True # Pretend we sent it, but actually leave it for Cron/Schedule
        
        try:
            return super(MailMail, self).send(auto_commit=auto_commit, raise_exception=raise_exception, **kwargs)
        except AccessError:
             # Try with sudo if access error occurs (common for mass mails sent by non-superusers)
             return super(MailMail, self.sudo()).send(auto_commit=auto_commit, raise_exception=raise_exception, **kwargs)
