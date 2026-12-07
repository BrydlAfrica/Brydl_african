"""Shared staff surface: profile, notifications, feedback.

Used by project_manager / qa / auditor (and a subset of routes is
reachable by annotators too — everyone gets a profile and feedback).
Admin reuses the same profile + messaging templates via their own
routes, but admin routes live in the admin blueprint where they always
have.
"""


from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from flask_wtf.csrf import ValidationError, validate_csrf
from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload
from wtforms import (
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    EqualTo,
    Length,
    Optional,
    ValidationError as FormValidationError,
)

from audit import log_event
from extensions import db
from models import (
    FeedbackReply,
    FeedbackThread,
    Notification,
    User,
    utc_now,
)

staff_bp = Blueprint("staff", __name__)

EXECUTIVE_STAFF_ROLES = {"admin", "project_manager", "pm", "hr", "qa", "auditor"}


# ---------- Forms ----------------------------------------------------------


class ProfileForm(FlaskForm):
    name = StringField(
        "Display name",
        validators=[
            DataRequired(message="Name is required."),
            Length(max=120),
        ],
    )
    submit = SubmitField("Save profile")


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField(
        "Current password",
        validators=[DataRequired(message="Enter your current password.")],
    )
    new_password = PasswordField(
        "New password",
        validators=[
            DataRequired(message="Enter a new password."),
            Length(min=10, max=128, message="Password must be at least 10 characters."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm new password",
        validators=[
            DataRequired(),
            EqualTo("new_password", message="Passwords must match."),
        ],
    )
    submit = SubmitField("Change password")

    def validate_current_password(self, field):
        if not current_user.check_password(field.data):
            raise FormValidationError("Current password is incorrect.")


class FeedbackForm(FlaskForm):
    kind = SelectField(
        "Message Type",
        choices=[
            ("feedback", "Support Desk / Feedback"),
            ("direct", "Direct Message to Contributor / Staff"),
            ("broadcast", "Announcement / Broadcast"),
        ],
        default="feedback",
    )
    recipient_id = SelectField(
        "Recipient",
        coerce=int,
        choices=[(0, "-- Select Recipient --")],
        validators=[Optional()],
    )
    target_role = SelectField(
        "Target Audience",
        choices=[
            ("all", "All Registered Users"),
            ("annotator", "Annotators Only"),
            ("staff", "All Executive Staff"),
            ("pm", "Project Managers"),
            ("hr", "HR Team"),
            ("qa", "QA Reviewers"),
            ("auditor", "Auditors"),
        ],
        default="all",
    )
    priority = SelectField(
        "Priority",
        choices=[("normal", "Normal"), ("urgent", "Urgent"), ("low", "Low")],
        default="normal",
    )
    subject = StringField(
        "Subject",
        validators=[DataRequired(message="Enter a subject."), Length(max=200)],
    )
    body = TextAreaField(
        "Message",
        validators=[
            DataRequired(message="Write a message."),
            Length(max=4000, message="Message is too long (max 4000 chars)."),
        ],
    )
    submit = SubmitField("Send Message")


class ReplyForm(FlaskForm):
    body = TextAreaField(
        "Reply",
        validators=[DataRequired(message="Reply cannot be empty."), Length(max=4000)],
    )
    submit = SubmitField("Send reply")


# ---------- Helpers --------------------------------------------------------


def _unread_bell_count(user_id: int) -> int:
    return db.session.scalar(
        select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
        )
    ) or 0


def _allowed_to_view_thread(thread: FeedbackThread) -> bool:
    if current_user.role == "admin":
        return True
    if thread.author_id == current_user.id or thread.recipient_id == current_user.id:
        return True
    if thread.kind == "broadcast":
        if not thread.target_role or thread.target_role == "all":
            return True
        if thread.target_role == "staff" and current_user.role in EXECUTIVE_STAFF_ROLES:
            return True
        return current_user.role == thread.target_role
    if thread.kind == "feedback" and current_user.role in EXECUTIVE_STAFF_ROLES:
        return True
    return False


# ---------- Profile --------------------------------------------------------


@staff_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """Self-serve profile: name + password. Email is admin-only to change
    (security: email = login identifier). Bank details live on the
    annotator-only /annotator/profile page.

    Two separate forms on the same page; the submit button's presence
    disambiguates which one to validate.
    """
    form = ProfileForm(obj=current_user)
    pw_form = PasswordChangeForm(formdata=None)
    submitted = request.form.get("form_name")
    if submitted == "profile" and form.validate_on_submit():
        current_user.name = form.name.data.strip()
        log_event(
            "profile.update",
            actor=current_user,
            entity_type="user",
            entity_id=current_user.id,
        )
        db.session.commit()
        flash("Profile saved.", "success")
        return redirect(url_for("staff.profile"))
    if submitted == "password":
        pw_form = PasswordChangeForm()
        if pw_form.validate_on_submit():
            current_user.set_password(pw_form.new_password.data)
            current_user.auth_version = (current_user.auth_version or 0) + 1
            log_event(
                "auth.password.change",
                actor=current_user,
                entity_type="user",
                entity_id=current_user.id,
            )
            db.session.commit()
            flash("Password changed. You'll need to sign in again on other devices.", "success")
            return redirect(url_for("staff.profile"))
    return render_template(
        "staff/profile.html",
        form=form,
        pw_form=pw_form,
        unread_notifications=_unread_bell_count(current_user.id),
    )


@staff_bp.route("/profile/notifications", methods=["POST"])
@login_required
def notification_prefs():
    """Persist the user's email-notification opt-in (Phase 13-H).

    Mirrors annotator.notification_prefs for staff roles (PM/QA/auditor/
    admin). Transactional mail always sends; this only controls the
    in-app bell-feed mirror.

    Returns:
        Redirect back to the staff profile page.
    """
    try:
        validate_csrf(request.form.get("csrf_token", ""))
    except ValidationError:
        flash("Security check failed. Please try again.", "warning")
        return redirect(url_for("staff.profile"))
    opt_in = request.form.get("email_opt_in") == "1"
    try:
        current_user.email_notifications_opt_in = opt_in
        log_event(
            "prefs.email_notifications",
            actor=current_user,
            entity_type="user",
            entity_id=current_user.id,
            detail={"enabled": opt_in},
            commit=True,
        )
        flash(
            "Email notifications "
            + ("enabled" if opt_in else "turned off") + ".",
            "success",
        )
    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Could not save notification preferences for %s.",
            current_user.id,
        )
        flash("Could not save preferences. Try again.", "danger")
    return redirect(url_for("staff.profile"))


# ---------- Notifications (bell) ------------------------------------------


@staff_bp.route("/notifications")
@login_required
def notifications():
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    stmt = (
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
    )
    pagination = db.paginate(stmt, page=page, per_page=30, error_out=False)
    # Mark first page as read when opened directly.
    if page == 1:
        db.session.execute(
            Notification.__table__.update()
            .where(
                Notification.user_id == current_user.id,
                Notification.read_at.is_(None),
            )
            .values(read_at=utc_now())
        )
        db.session.commit()
    return render_template(
        "staff/notifications.html",
        pagination=pagination,
        items=pagination.items,
        unread_notifications=0,
    )


# ---------- Feedback composer + inbox -------------------------------------


@staff_bp.route("/feedback", methods=["GET", "POST"])
@login_required
def feedback_inbox():
    """Communications Hub & In-App Messaging.

    - Executive Staff (Admin, PM, HR, QA, Auditor) can send direct 1-on-1
      messages, broadcast announcements, and respond to support feedback.
    - Annotators and staff can communicate with the desk, receive direct
      messages, and read role-targeted broadcasts.
    """
    is_exec = current_user.role in EXECUTIVE_STAFF_ROLES
    form = FeedbackForm()
    reply_form = ReplyForm()

    if is_exec:
        users = db.session.scalars(
            select(User)
            .where(User.is_active.is_(True), User.id != current_user.id)
            .order_by(User.name.asc())
        ).all()
        form.recipient_id.choices = [(0, "-- Select Recipient --")] + [
            (u.id, f"{u.name} ({u.email}) — [{u.role.upper()}]") for u in users
        ]

    if form.validate_on_submit():
        chosen_kind = form.kind.data if is_exec else "feedback"
        recipient_id = None
        target_role = None
        priority = form.priority.data if is_exec else "normal"

        if chosen_kind == "direct":
            if not form.recipient_id.data or form.recipient_id.data == 0:
                flash("Please select a recipient for your direct message.", "warning")
                return redirect(url_for("staff.feedback_inbox"))
            target_user = db.session.get(User, form.recipient_id.data)
            if not target_user or not target_user.is_active:
                flash("Recipient not found or is inactive.", "danger")
                return redirect(url_for("staff.feedback_inbox"))
            recipient_id = target_user.id
        elif chosen_kind == "broadcast":
            if not is_exec:
                abort(403)
            target_role = form.target_role.data or "all"
        else:
            chosen_kind = "feedback"

        thread = FeedbackThread(
            kind=chosen_kind,
            subject=form.subject.data.strip(),
            body=form.body.data.strip(),
            author_id=current_user.id,
            recipient_id=recipient_id,
            target_role=target_role,
            priority=priority,
            status="new",
        )
        db.session.add(thread)
        db.session.flush()

        from notifications import notify as _notify

        if chosen_kind == "direct" and recipient_id:
            target_user = db.session.get(User, recipient_id)
            if target_user:
                _notify(
                    target_user,
                    "message.direct",
                    payload={
                        "thread_id": thread.id,
                        "subject": thread.subject,
                        "from": current_user.name,
                        "priority": priority,
                    },
                )
            log_event(
                "message.direct.send",
                actor=current_user,
                entity_type="feedback_thread",
                entity_id=thread.id,
                detail={
                    "recipient_id": recipient_id,
                    "subject": thread.subject,
                    "priority": priority,
                },
            )
            flash(f"Direct message sent to {target_user.name}.", "success")
        elif chosen_kind == "broadcast":
            stmt = select(User).where(User.is_active.is_(True))
            if target_role == "all":
                pass
            elif target_role == "staff":
                stmt = stmt.where(User.role.in_(EXECUTIVE_STAFF_ROLES))
            elif target_role in ("pm", "project_manager"):
                stmt = stmt.where(User.role.in_(["pm", "project_manager"]))
            else:
                stmt = stmt.where(User.role == target_role)

            recipients = db.session.scalars(stmt).all()
            for r in recipients:
                if r.id == current_user.id:
                    continue
                _notify(
                    r,
                    "broadcast.new",
                    payload={
                        "thread_id": thread.id,
                        "subject": thread.subject,
                        "priority": priority,
                    },
                )
            log_event(
                "broadcast.send",
                actor=current_user,
                entity_type="feedback_thread",
                entity_id=thread.id,
                detail={
                    "subject": thread.subject,
                    "target_role": target_role,
                    "recipients": len(recipients),
                },
            )
            flash(f"Announcement broadcasted to {len(recipients)} users.", "success")
        else:
            admins = db.session.scalars(
                select(User).where(
                    User.role.in_(["admin", "project_manager", "pm"]), User.is_active.is_(True)
                )
            ).all()
            for a in admins:
                if a.id == current_user.id:
                    continue
                _notify(
                    a,
                    "feedback.new",
                    payload={
                        "thread_id": thread.id,
                        "subject": thread.subject,
                        "from": current_user.name,
                    },
                )
            log_event(
                "feedback.create",
                actor=current_user,
                entity_type="feedback_thread",
                entity_id=thread.id,
                detail={"subject": thread.subject},
            )
            flash("Your message has been sent to the support desk.", "success")

        db.session.commit()
        return redirect(url_for("staff.feedback_inbox"))

    tab = request.args.get("tab", "all").strip().lower()
    page = max(request.args.get("page", 1, type=int) or 1, 1)

    base_query = (
        select(FeedbackThread)
        .options(
            joinedload(FeedbackThread.author),
            joinedload(FeedbackThread.recipient),
        )
        .order_by(
            FeedbackThread.priority == "urgent",
            FeedbackThread.status == "resolved",
            FeedbackThread.created_at.desc(),
        )
    )

    if current_user.role == "admin":
        if tab == "direct":
            base_query = base_query.where(FeedbackThread.kind == "direct")
        elif tab == "feedback":
            base_query = base_query.where(FeedbackThread.kind == "feedback")
        elif tab == "broadcasts":
            base_query = base_query.where(FeedbackThread.kind == "broadcast")
    elif is_exec:
        condition = or_(
            FeedbackThread.author_id == current_user.id,
            FeedbackThread.recipient_id == current_user.id,
            FeedbackThread.kind == "feedback",
            FeedbackThread.kind == "broadcast",
        )
        base_query = base_query.where(condition)
        if tab == "direct":
            base_query = base_query.where(FeedbackThread.kind == "direct")
        elif tab == "feedback":
            base_query = base_query.where(FeedbackThread.kind == "feedback")
        elif tab == "broadcasts":
            base_query = base_query.where(FeedbackThread.kind == "broadcast")
    else:
        condition = or_(
            FeedbackThread.author_id == current_user.id,
            FeedbackThread.recipient_id == current_user.id,
            (
                (FeedbackThread.kind == "broadcast")
                & (
                    (FeedbackThread.target_role.is_(None))
                    | (FeedbackThread.target_role == "all")
                    | (FeedbackThread.target_role == current_user.role)
                )
            ),
        )
        base_query = base_query.where(condition)
        if tab == "direct":
            base_query = base_query.where(FeedbackThread.kind == "direct")
        elif tab == "feedback":
            base_query = base_query.where(FeedbackThread.kind == "feedback")
        elif tab == "broadcasts":
            base_query = base_query.where(FeedbackThread.kind == "broadcast")

    threads = db.paginate(base_query, page=page, per_page=20, error_out=False)

    broadcast_stmt = select(FeedbackThread).where(FeedbackThread.kind == "broadcast")
    if not is_exec:
        broadcast_stmt = broadcast_stmt.where(
            (FeedbackThread.target_role.is_(None))
            | (FeedbackThread.target_role == "all")
            | (FeedbackThread.target_role == current_user.role)
        )
    broadcasts = db.session.scalars(
        broadcast_stmt.order_by(FeedbackThread.created_at.desc()).limit(10)
    ).all()

    unread = _unread_bell_count(current_user.id)
    return render_template(
        "staff/feedback.html",
        threads=threads.items if hasattr(threads, "items") else threads,
        pagination=threads if hasattr(threads, "has_next") else None,
        broadcasts=broadcasts,
        form=form,
        reply_form=reply_form,
        unread_notifications=unread,
        is_exec=is_exec,
        active_tab=tab,
    )


@staff_bp.route("/feedback/<int:thread_id>", methods=["GET", "POST"])
@login_required
def feedback_thread(thread_id: int):
    thread = db.session.get(FeedbackThread, thread_id)
    if thread is None:
        abort(404)
    if not _allowed_to_view_thread(thread):
        abort(403)

    form = ReplyForm()
    is_exec = current_user.role in EXECUTIVE_STAFF_ROLES
    is_author = thread.author_id == current_user.id
    is_recipient = thread.recipient_id == current_user.id

    can_reply = (
        current_user.role == "admin"
        or is_author
        or is_recipient
        or (is_exec and thread.kind == "feedback")
    )

    if form.validate_on_submit():
        if not can_reply or thread.kind == "broadcast":
            abort(403)

        reply = FeedbackReply(
            thread_id=thread.id,
            author_id=current_user.id,
            body=form.body.data.strip(),
        )
        db.session.add(reply)

        if thread.status == "new":
            thread.status = "reviewed"
        elif thread.status == "resolved":
            thread.status = "reviewed"

        from notifications import notify as _notify

        if is_author:
            if thread.recipient:
                _notify(
                    thread.recipient,
                    "message.reply",
                    payload={
                        "thread_id": thread.id,
                        "subject": thread.subject,
                        "from": current_user.name,
                    },
                )
            else:
                for staff in db.session.scalars(
                    select(User).where(
                        User.role.in_(["admin", "pm"]), User.is_active.is_(True)
                    )
                ).all():
                    _notify(
                        staff,
                        "feedback.reply",
                        payload={
                            "thread_id": thread.id,
                            "subject": thread.subject,
                            "from": current_user.name,
                        },
                    )
        else:
            _notify(
                thread.author,
                "message.reply" if thread.kind == "direct" else "feedback.reply",
                payload={
                    "thread_id": thread.id,
                    "subject": thread.subject,
                    "from": current_user.name,
                },
            )

        log_event(
            "feedback.reply",
            actor=current_user,
            entity_type="feedback_thread",
            entity_id=thread.id,
        )
        db.session.commit()
        flash("Reply sent.", "success")
        return redirect(url_for("staff.feedback_thread", thread_id=thread.id))

    unread = _unread_bell_count(current_user.id)
    return render_template(
        "staff/feedback_thread.html",
        thread=thread,
        form=form,
        unread_notifications=unread,
        can_reply=can_reply,
        is_exec=is_exec,
    )


@staff_bp.route("/feedback/<int:thread_id>/resolve", methods=["POST"])
@login_required
def feedback_resolve(thread_id: int):
    try:
        validate_csrf(request.form.get("csrf_token", ""))
    except ValidationError:
        flash("Security check failed. Please reload and try again.", "warning")
        return redirect(url_for("staff.feedback_thread", thread_id=thread_id))

    thread = db.session.get(FeedbackThread, thread_id)
    if thread is None:
        abort(404)

    is_exec = current_user.role in EXECUTIVE_STAFF_ROLES
    is_author = thread.author_id == current_user.id

    if not (current_user.role == "admin" or is_exec or is_author):
        abort(403)

    if thread.status == "resolved":
        thread.status = "reviewed"
        thread.resolved_at = None
        action_text = "reopened"
    else:
        thread.status = "resolved"
        thread.resolved_at = utc_now()
        action_text = "resolved"

    from notifications import notify as _notify

    if is_author and thread.recipient:
        _notify(
            thread.recipient,
            f"feedback.{action_text}",
            payload={"thread_id": thread.id, "subject": thread.subject},
        )
    elif not is_author:
        _notify(
            thread.author,
            f"feedback.{action_text}",
            payload={"thread_id": thread.id, "subject": thread.subject},
        )

    log_event(
        f"feedback.{action_text}",
        actor=current_user,
        entity_type="feedback_thread",
        entity_id=thread.id,
    )
    db.session.commit()
    flash(f"Thread marked as {action_text}.", "success")
    return redirect(url_for("staff.feedback_thread", thread_id=thread.id))
