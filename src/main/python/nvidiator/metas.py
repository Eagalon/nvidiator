# Nvidiator Android: ONE base metaclass for every class an add-on can mix. ROOT CAUSE of the
# "metaclass conflict" some add-ons (Audio Themes) hit: ABCMeta, guiHelper.SIPABCMeta and the
# metaclasses of ScriptableObject / AutoPropertyObject were unrelated, so a class that named
# one explicitly (metaclass=SIPABCMeta) while also inheriting another, or mixed bases that
# carry different ones, was refused by Python. Now they all descend from SIPABCMeta, so any
# mix of them resolves to the most specific one.
import abc


class SIPABCMeta(abc.ABCMeta):
	"""Permissive base metaclass, as NVDA's gui.guiHelper.SIPABCMeta (dialogs stay instantiable)."""
