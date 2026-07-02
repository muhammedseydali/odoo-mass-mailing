# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from dateutil.relativedelta import relativedelta
import logging

from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

class MailingScheduler(models.Model):
    _name = 'mailing.scheduler'
    _description = 'Mailing Scheduler'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Schedule Name', required=True, tracking=True)
    mailing_id = fields.Many2one('mailing.mailing', string='Mailing Template', required=True, domain=[('state', 'in', ['draft', 'done', 'in_queue', 'sending'])], tracking=True)
    scheduled_date = fields.Datetime(string='Next Execution', required=True, tracking=True, default=fields.Datetime.now)
    
    interval_number = fields.Integer(string='Interval Number', default=1, required=True)
    interval_type = fields.Selection([
        ('minutes', 'Minutes'),
        ('hours', 'Hours'),
        ('days', 'Days'),
        ('weeks', 'Weeks'),
        ('months', 'Months')
    ], string='Interval Unit', default='days', required=True)
    
    is_recurring = fields.Boolean(string='Recurring', default=True)
    active = fields.Boolean(string='Active', default=True, tracking=True)
    
    # Observability & Reliability
    last_run = fields.Datetime(string='Last Run', readonly=True)
    last_status = fields.Selection([('success', 'Success'), ('failed', 'Failed')], string='Last Status', readonly=True)
    last_error = fields.Text(string='Last Error', readonly=True)
    failure_count = fields.Integer(string='Failure Count', default=0, readonly=True)

    # Dynamic Batching Fields
    use_dynamic_batching = fields.Boolean(string='Dynamic Batching')
    batch_size = fields.Integer(string='Batch Size', default=50)
    sent_count = fields.Integer(string='Sent Count', default=0, readonly=True)
    total_count = fields.Integer(string='Total Count', default=0, readonly=True)

    # Reporting Layer Fields
    batch_mailing_ids = fields.One2many(
        'mailing.mailing', 'scheduler_id',
        string="Batch Mailings", readonly=True
    )

    batch_count = fields.Integer(string="Batches Count", compute="_compute_batch_stats")
    sent_total = fields.Integer(string="Sent", compute="_compute_batch_stats")
    opened_total = fields.Integer(string="Opened", compute="_compute_batch_stats")
    clicked_total = fields.Integer(string="Clicked", compute="_compute_batch_stats")

    open_rate = fields.Float(string="Open Rate (%)", compute="_compute_batch_stats")
    click_rate = fields.Float(string="Click Rate (%)", compute="_compute_batch_stats")

    def _compute_batch_stats(self):
        from odoo.tools import float_round
        Trace = self.env['mailing.trace'].sudo()

        for sched in self:
            mailings = sched.batch_mailing_ids
            sched.batch_count = len(mailings)

            if not mailings:
                sched.sent_total = 0
                sched.opened_total = 0
                sched.clicked_total = 0
                sched.open_rate = 0.0
                sched.click_rate = 0.0
                continue

            # Group trace_status counts for all batch mailings in one query
            # mass_mailing_id is the correct field in mailing.trace
            groups = Trace.read_group(
                domain=[('mass_mailing_id', 'in', mailings.ids)],
                fields=['trace_status'],
                groupby=['trace_status'],
                lazy=False,
            )

            counts = {g['trace_status']: g['__count'] for g in groups}

            # Odoo 18 Status Mapping:
            # - 'sent': Delivered (technical name for delivered)
            # - 'open': Opened
            # - 'reply': Replied
            
            # Total sent should include all that were delivered (even if now opened/replied)
            sent = counts.get('sent', 0) + counts.get('delivered', 0) + \
                   counts.get('open', 0) + counts.get('opened', 0) + \
                   counts.get('reply', 0) + counts.get('replied', 0)
                   
            opened = counts.get('open', 0) + counts.get('opened', 0)
            
            # Clicks are tracked via links_click_datetime in Odoo 18
            clicked = Trace.search_count([
                ('mass_mailing_id', 'in', mailings.ids),
                ('links_click_datetime', '!=', False)
            ])

            sched.sent_total = sent
            sched.opened_total = opened
            sched.clicked_total = clicked

            sched.open_rate = float_round((opened / sent), 4) if sent else 0.0
            sched.click_rate = float_round((clicked / sent), 4) if sent else 0.0

    def action_open_batches(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Batches"),
            "res_model": "mailing.mailing",
            "view_mode": "list,form",
            "domain": [("scheduler_id", "=", self.id)],
            "context": {"search_default_groupby_state": 1},
        }

    def action_open_traces(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Mailing Traces"),
            "res_model": "mailing.trace",
            "view_mode": "list,form",
            "domain": [("mass_mailing_id", "in", self.batch_mailing_ids.ids)],
        }

    def action_open_traces_opened(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Opened Traces"),
            "res_model": "mailing.trace",
            "view_mode": "list,form",
            "domain": [
                ("mass_mailing_id", "in", self.batch_mailing_ids.ids),
                ("trace_status", "in", ["opened", "open"]),
            ],
        }

    def action_open_traces_clicked(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Clicked Traces"),
            "res_model": "mailing.trace",
            "view_mode": "list,form",
            "domain": [
                ("mass_mailing_id", "in", self.batch_mailing_ids.ids),
                ("links_click_datetime", "!=", False),
            ],
        }

    @api.constrains('interval_number', 'interval_type')
    def _check_interval_minutes(self):
        for record in self:
            if record.interval_type == 'minutes' and record.interval_number < 5:
                raise ValidationError("Recurring interval must be at least 5 minutes.")
    
    def _get_next_execution_date(self):
        self.ensure_one()
        # Use fields.Datetime.now() to ensure next run is calculated from actual execution time
        current = fields.Datetime.now()
        if self.interval_type == 'minutes':
            return current + relativedelta(minutes=self.interval_number)
        elif self.interval_type == 'hours':
            return current + relativedelta(hours=self.interval_number)
        elif self.interval_type == 'days':
            return current + relativedelta(days=self.interval_number)
        elif self.interval_type == 'weeks':
            return current + relativedelta(weeks=self.interval_number)
        elif self.interval_type == 'months':
            return current + relativedelta(months=self.interval_number)
        return current + relativedelta(days=1)

    @api.model
    def _cron_process_schedulers(self):
        """Find due schedulers and execute them."""
        _logger.info("Email Scheduler: Starting _cron_process_schedulers")
        # Find active schedulers where scheduled_date <= NOW
        schedulers = self.search([
            ('active', '=', True),
            ('scheduled_date', '<=', fields.Datetime.now())
        ])
        _logger.info(f"Email Scheduler: Found {len(schedulers)} due schedulers")
        
        for scheduler in schedulers:
            try:
                # 1. Lock the row to prevent race conditions
                with self.env.cr.savepoint():
                    self.env.cr.execute("SELECT id FROM mailing_scheduler WHERE id = %s FOR UPDATE NOWAIT", (scheduler.id,))
            except Exception:
                _logger.info(f"Email Scheduler: Scheduler {scheduler.id} is locked by another transaction, skipping.")
                continue
            
            # 2. Re-check condition after lock (in case another worker just finished it)
            scheduler.invalidate_recordset(['scheduled_date', 'active'])
            if not scheduler.active or scheduler.scheduled_date > fields.Datetime.now():
                _logger.info(f"Email Scheduler: Scheduler {scheduler.id} was already processed.")
                continue

            _logger.info(f"Email Scheduler: Processing {scheduler.name} (ID: {scheduler.id})")
            
            # 3. Process with Error Handling
            # We use a separate savepoint for the actual processing logic so we can catch errors
            # and write the error status to the scheduler record instead of rolling back everything.
            try:
                with self.env.cr.savepoint():
                    scheduler.action_process_schedule()
                    # If success:
                    scheduler.write({
                        'last_run': fields.Datetime.now(),
                        'last_status': 'success',
                        'last_error': False,
                        'failure_count': 0
                    })
            except Exception as e:
                _logger.error(f"Failed to process scheduler {scheduler.name} ({scheduler.id}): {e}")
                # Update failure status (committed even if processing failed due to savepoint structure above, 
                # but we need to ensure this write happens outside the failed savepoint? 
                # No, 'with self.env.cr.savepoint()' rollback happens on exit. 
                # So we need to write failure status here.
                # NOTE: In Odoo, if the inner savepoint rolls back, we are back to the state before it.
                # So we can now write the error details safely to the DB.
                try:
                    scheduler.write({
                        'last_run': fields.Datetime.now(),
                        'last_status': 'failed',
                        'last_error': str(e),
                        'failure_count': scheduler.failure_count + 1
                    })
                    # Pause if too many failures
                    if scheduler.failure_count >= 5:
                        scheduler.active = False
                        _logger.warning(f"Scheduler {scheduler.name} paused due to excessive failures.")
                except Exception as write_err:
                    _logger.error(f"Failed to write error status for scheduler {scheduler.id}: {write_err}")

    def action_process_schedule(self):
        self.ensure_one()
        
        # --- Dynamic Batching Logic ---
        if self.use_dynamic_batching:
            # 1. Evaluate Logic (Find remaining recipients)
            mailing = self.mailing_id
            res_model = mailing.mailing_model_real
            # Use safe_eval for security
            from odoo.tools.safe_eval import safe_eval
            domain = safe_eval(mailing.mailing_domain) if mailing.mailing_domain else []
            
            # Fetch just the next batch using offset/limit
            # This is much more efficient than fetching all IDs
            batch_ids = self.env[res_model].search(domain, offset=self.sent_count, limit=self.batch_size).ids
            
            # For total count, we can do a count() query
            # Optimally we should only do this once or periodically, but for now every run is safer for dynamic lists
            self.total_count = self.env[res_model].search_count(domain)
            
            if not batch_ids:
                # Done! No more recipients found at this offset.
                _logger.info(f"Scheduler {self.name}: Dynamic Batching Completed. Processed {self.sent_count}/{self.total_count}")
                
                if self.is_recurring:
                     # Stream Processing Mode:
                     # If recurring, we DO NOT reset sent_count. We wait for NEW records to appear.
                     # This avoids infinite looping over the same people.
                     # We just schedule the next check.
                     _logger.info(f"Scheduler {self.name}: No new recipients. Waiting for next interval...")
                     self.scheduled_date = self._get_next_execution_date()
                else:
                     # Throttled Blast Mode:
                     # Job done. Deactivate.
                     self.active = False
                return

            # 2. Create Partial Mailing for this batch
            new_domain = [('id', 'in', batch_ids)]
            
            # Start/End for display purposes
            start_num = self.sent_count + 1
            end_num = self.sent_count + len(batch_ids)

            new_mailing = mailing.copy({
                # Customer-facing (do NOT include batch)
                'subject': mailing.subject,

                # Internal tracking only (shown in Odoo record title)
                'name': f"{mailing.subject} (Batch {start_num}-{end_num})",

                'schedule_date': fields.Datetime.now(),
                'state': 'draft',
                'scheduler_id': self.id,
                'mailing_domain': str(new_domain),
                # When dynamic batching, disable internal batching to avoid double-processing
                'use_batch_sending': False, 
            })
            
            # 3. Send
            new_mailing.action_put_in_queue()
            
            # 4. Update Progress
            self.sent_count += len(batch_ids)
            
            # 5. Schedule Next Batch (Immediate/Interval?)
            # User said "Interval = 5 minutes -> Batch 1 6:00, Batch 2 6:05"
            # So we use the standard interval for the NEXT batch.
            # We do NOT finish the general schedule yet. We only schedule the next "step" of this batch run.
            # So we effectively "recur" immediately with the defined interval until finished.
            
            self.scheduled_date = self._get_next_execution_date()
            
            _logger.info(f"Scheduler {self.name}: Processed dynamic batch {len(batch_ids)} recipients. Progress: {self.sent_count}/{self.total_count}")
            
            return

        # --- Standard Logic (Non-Dynamic) ---
        
        # 1. Clone the Mailing
        # context defaults can be set to reset state to draft (though copy usually handles this)
        new_mailing = self.mailing_id.copy({
            'subject': f"{self.mailing_id.subject}",
            'schedule_date': False, # Clear user set schedule from template
            'state': 'draft',
            'scheduler_id': self.id, # Link for traceability
        })
        
        # 2. Set Schedule on the new Mailing
        # Use simple current time. 
        # (Optional: if you want the mailing itself to be scheduled in the future vs sent now)
        new_mailing.write({
            'schedule_date': fields.Datetime.now(), 
        })
        
        # 3. Launch the Mailing (put in queue)
        new_mailing.action_put_in_queue()
        
        _logger.info(f"Scheduler {self.name}: Created and queued mailing {new_mailing.id}")
        
        # 4. Update Next Schedule (or Deactivate if not recurring)
        if self.is_recurring:
            self.scheduled_date = self._get_next_execution_date()
        else:
            self.active = False
