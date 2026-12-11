from django import forms

from .models import Job, Note


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": ".pdf,.docx,.txt", "multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(d, initial) for d in data]
        return [single(data, initial)] if data else []


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = ["title", "department", "employment_type", "workplace", "city", "country", "description",
                  "must_have", "nice_to_have", "min_years", "education_level", "salary_min", "salary_max",
                  "salary_currency", "salary_period", "show_salary", "valid_through", "status"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 16}),
            "must_have": forms.Textarea(attrs={"rows": 2, "placeholder": "e.g. Python, Django, PostgreSQL"}),
            "nice_to_have": forms.Textarea(attrs={"rows": 2, "placeholder": "e.g. Docker, AWS"}),
            "valid_through": forms.DateInput(attrs={"type": "date"}),
        }

    def clean(self):
        data = super().clean()
        lo, hi = data.get("salary_min"), data.get("salary_max")
        if lo and hi and lo > hi:
            self.add_error("salary_max", "Maximum must be at least the minimum.")
        return data


class WeightsForm(forms.Form):
    """Let recruiters tune how much each part of the score counts (0 turns it off)."""
    must_have = forms.IntegerField(min_value=0, max_value=100, label="Must-have skills")
    requirements = forms.IntegerField(min_value=0, max_value=100, label="Job requirements")
    experience = forms.IntegerField(min_value=0, max_value=100, label="Experience")
    nice_to_have = forms.IntegerField(min_value=0, max_value=100, label="Nice-to-have skills")
    keywords = forms.IntegerField(min_value=0, max_value=100, label="Keyword relevance")
    education = forms.IntegerField(min_value=0, max_value=100, label="Education")

    def clean(self):
        data = super().clean()
        if self.is_valid() and not any(data.values()):
            raise forms.ValidationError("At least one weight must be above zero.")
        return data


class BulkUploadForm(forms.Form):
    files = MultipleFileField(label="Resumes (PDF, DOCX or TXT)")


class ApplyForm(forms.Form):
    full_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField()
    phone = forms.CharField(max_length=32, required=False)
    resume_file = forms.FileField(required=False, label="Resume (PDF, DOCX or TXT)",
                                  widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.docx,.txt"}))
    saved_resume = forms.ChoiceField(required=False, label="Or use a saved resume")
    cover_letter = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), required=False,
                                   label="Cover letter (optional)", max_length=5000)
    consent = forms.BooleanField(label="I agree that this employer may process my application data for "
                                       "this job, as described in the Privacy Policy.")

    def __init__(self, *args, saved_resumes=None, **kwargs):
        super().__init__(*args, **kwargs)
        saved = list(saved_resumes or [])
        if saved:
            self.fields["saved_resume"].choices = [("", "— Upload a new file —")] + [
                (str(r.pk), r.original_name) for r in saved]
        else:
            del self.fields["saved_resume"]

    def clean(self):
        data = super().clean()
        if not data.get("resume_file") and not data.get("saved_resume"):
            self.add_error("resume_file", "Attach your resume.")
        return data


class NoteForm(forms.ModelForm):
    class Meta:
        model = Note
        fields = ["body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 3, "placeholder": "Add a note for your team…"})}
        labels = {"body": ""}


class ResumeUploadForm(forms.Form):
    file = forms.FileField(label="Resume (PDF, DOCX or TXT)",
                           widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.docx,.txt"}))
