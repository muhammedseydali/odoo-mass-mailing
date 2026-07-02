{
    'name': 'Mass Mailing Advanced',
    'version': '18.0.1.0.0',
    'category': 'Marketing/Email Marketing',
    'summary': 'Advanced features for Mass Mailing: Batch Sending and Scheduling',
    'description': """
        Mass Mailing Advanced
        =====================
        
        Enhance your Odoo Mass Mailing with advanced batching and scheduling capabilities. 
        Perfect for managing large email campaigns and controlling the flow of outgoing messages to prevent server overload.

        Features:
        - **Batch Sending**: Throttle email sending by splitting the queue into controlled batches.
        - **Configurable Limits**: Easily set batch size and execution interval.
        - **Enhanced Scheduling**: Robust logic to support "Send Later" execution.
        - **Manual Launch Control**: Dedicated button to start batch campaigns immediately, bypassing the scheduler.
    """,
    'author': 'Muhammed Seydali',
    'depends': ['mass_mailing'],
    "data": [
        "security/ir.model.access.csv",
        "views/mailing_mailing_views.xml",
        "views/mailing_scheduler_views.xml",
        "wizard/mailing_batch_wizard_views.xml",
        "data/mailing_scheduler_cron.xml",
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
