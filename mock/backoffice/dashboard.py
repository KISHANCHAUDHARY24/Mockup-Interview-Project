"""The numbers on the first admin page. Only totals: no names and no answers."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.db.models import Avg, Count, Min
from django.db.models.functions import Lower, Trim, TruncDate
from django.utils import timezone

from mock.models import ContactMessage, InterviewSession

CHART_DAYS = 14
SUMMARY_DAYS = 30
TOP_ROLES = 5


def _per_day(queryset, field):
    """Rows per day for the last CHART_DAYS days, also the days with none, and each bar's height in percent."""
    today = timezone.localdate()
    first = today - timedelta(days=CHART_DAYS - 1)
    counts = dict(queryset.filter(**{f'{field}__date__gte': first}).annotate(day=TruncDate(field))
                  .order_by().values_list('day').annotate(Count('pk')))
    days = [first + timedelta(days=n) for n in range(CHART_DAYS)]
    highest = max(counts.values(), default=0)
    return {
        'total': sum(counts.values()),
        'highest': highest,
        'days': [{'date': day, 'count': counts.get(day, 0),
                  'height': round(100 * counts.get(day, 0) / highest) if highest else 0} for day in days],
    }


def _top_roles(interviews):
    """The most practised jobs. "Python Developer" and "python developer" count as one."""
    rows = list(interviews.annotate(role=Lower(Trim('job_role'))).exclude(role='').order_by()
                .values('role').annotate(count=Count('pk'), name=Min(Trim('job_role')))
                .order_by('-count', 'role')[:TOP_ROLES])
    highest = rows[0]['count'] if rows else 0
    return [{'name': row['name'], 'count': row['count'], 'width': round(100 * row['count'] / highest)} for row in rows]


def build_dashboard():
    now = timezone.now()
    recent = InterviewSession.objects.filter(date__gte=now - timedelta(days=SUMMARY_DAYS))
    summary = recent.aggregate(count=Count('pk'), average=Avg('overall_score'))
    return {
        'summary_days': SUMMARY_DAYS,
        'chart_days': CHART_DAYS,
        'users': User.objects.count(),
        'new_users': User.objects.filter(date_joined__gte=now - timedelta(days=SUMMARY_DAYS)).count(),
        'interviews': summary['count'],
        'average_score': summary['average'],
        'open_messages': ContactMessage.objects.filter(status=ContactMessage.Status.NEW).count(),
        'charts': [
            {'title': 'Interviews per day', 'unit': 'interview', **_per_day(InterviewSession.objects, 'date')},
            {'title': 'New users per day', 'unit': 'new user', **_per_day(User.objects, 'date_joined')},
        ],
        'roles': _top_roles(recent),
    }
