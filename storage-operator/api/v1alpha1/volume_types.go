/*
Copyright 2021.

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
*/

package v1alpha1

import (
	"errors"
	"fmt"

	corev1 "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/api/resource"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/apimachinery/pkg/types"
)

// EDIT THIS FILE!  THIS IS SCAFFOLDING FOR YOU TO OWN!
// NOTE: json tags are required.  Any new fields you add must have json tags for the fields to be serialized.

type SparseLoopDeviceVolumeSource struct {
	// Size of the generated sparse file backing the PersistentVolume.
	Size resource.Quantity `json:"size"`
}

type RawBlockDeviceVolumeSource struct {
	// Path of the block device on the node to back the PersistentVolume.
	DevicePath string `json:"devicePath"`
}

type LVMLVSource struct {
	// Name of the LVM VolumeGroup on the node to create the LVM LogicalVolume to back
	// the PersistentVolume
	VGName string `json:"vgName"`
	// Size of the created LVM LogicalVolume backing the PersistentVolume
	Size resource.Quantity `json:"size"`
}

type VolumeSource struct {
	SparseLoopDevice *SparseLoopDeviceVolumeSource `json:"sparseLoopDevice,omitempty"`
	RawBlockDevice   *RawBlockDeviceVolumeSource   `json:"rawBlockDevice,omitempty"`
	LVMLogicalVolume *LVMLVSource                  `json:"lvmLogicalVolume,omitempty"`
}

// VolumeSpec defines the desired state of Volume
type VolumeSpec struct {
	// INSERT ADDITIONAL SPEC FIELDS - desired state of cluster
	// Important: Run "make" to regenerate code after modifying this file

	// Name of the node on which the volume is available.
	NodeName types.NodeName `json:"nodeName"`

	// Name of the StorageClass that gets assigned to the volume. Also, any
	// mount options are copied from the StorageClass to the
	// PersistentVolume if present.
	StorageClassName string `json:"storageClassName"`

	// How the volume is intended to be consumed, either Block or Filesystem
	// (default is Filesystem).
	// +optional
	// +kubebuilder:validation:Enum=Filesystem;Block
	Mode corev1.PersistentVolumeMode `json:"mode,omitempty"`

	// Template for the underlying PersistentVolume.
	// +optional
	Template PersistentVolumeTemplateSpec `json:"template,omitempty"`

	VolumeSource `json:",inline"`
}

// Describes the PersistentVolume that will be created to back the Volume.
type PersistentVolumeTemplateSpec struct {
	// Standard object's metadata.
	// +optional
	// +kubebuilder:pruning:PreserveUnknownFields
	Metadata metav1.ObjectMeta `json:"metadata,omitempty"`
	// Specification of the Persistent Volume.
	// +optional
	Spec corev1.PersistentVolumeSpec `json:"spec,omitempty"`
}

type VolumePhase string

// TODO: kept for temporary compatibility, to be removed.
// "Enum" representing the phase of a volume.
const (
	VolumeFailed      VolumePhase = "Failed"
	VolumePending     VolumePhase = "Pending"
	VolumeAvailable   VolumePhase = "Available"
	VolumeTerminating VolumePhase = "Terminating"
)

type ConditionReason string

// TODO: replace those by more fine-grained ones.
// "Enum" representing the error codes of the Failed state.
const (
	ReasonPending     ConditionReason = "Pending"
	ReasonTerminating ConditionReason = "Terminating"

	ReasonInternalError    ConditionReason = "InternalError"
	ReasonCreationError    ConditionReason = "CreationError"
	ReasonDestructionError ConditionReason = "DestructionError"
	ReasonUnavailableError ConditionReason = "UnavailableError"
)

type VolumeConditionType string

const (
	// VolumeReady means Volume is ready to be used.
	VolumeReady VolumeConditionType = "Ready"
)

type VolumeCondition struct {
	// Type of volume condition.
	// +kubebuilder:validation:Enum=Ready
	Type VolumeConditionType `json:"type"`
	// Status of the condition, one of True, False, Unknown.
	// +kubebuilder:validation:Enum=True;False;Unknown
	Status corev1.ConditionStatus `json:"status"`
	// Last time the condition was updated (optional).
	LastUpdateTime metav1.Time `json:"lastUpdateTime,omitempty"`
	// Last time the condition transited from one status to another (optional).
	LastTransitionTime metav1.Time `json:"lastTransitionTime,omitempty"`
	// Unique, one-word, CamelCase reason for the condition's last transition.
	// +kubebuilder:validation:Enum=Pending;Terminating;InternalError;CreationError;DestructionError;UnavailableError
	Reason ConditionReason `json:"reason,omitempty"`
	// Human readable message indicating details about last transition.
	Message string `json:"message,omitempty"`
}

// VolumeStatus defines the observed state of Volume
type VolumeStatus struct {
	// INSERT ADDITIONAL STATUS FIELD - define observed state of cluster
	// Important: Run "make" to regenerate code after modifying this file

	// List of conditions through which the Volume has or has not passed.
	// +listType=map
	// +listMapKey=type
	Conditions []VolumeCondition `json:"conditions,omitempty"`

	// Job in progress
	Job string `json:"job,omitempty"`
	// Name of the underlying block device.
	DeviceName string `json:"deviceName,omitempty"`
}

//+kubebuilder:object:root=true
//+kubebuilder:subresource:status
//+kubebuilder:resource:scope=Cluster
//+kubebuilder:printcolumn:name="Node",type="string",JSONPath=".spec.nodeName",description="The node on which the volume is available"
//+kubebuilder:printcolumn:name="StorageClass",type="string",JSONPath=".spec.storageClassName",description="The storage class of the volume"

// Volume is the Schema for the volumes API
type Volume struct {
	metav1.TypeMeta `json:",inline"`

	// metadata is a standard object metadata
	// +optional
	metav1.ObjectMeta `json:"metadata,omitzero"`

	// spec defines the desired state of Volume
	// +optional
	Spec VolumeSpec `json:"spec,omitempty"`

	// status defines the observed state of Volume
	// +optional
	Status VolumeStatus `json:"status,omitzero"`
}

// Set a condition for the volume.
//
// If a condition of this type already exists it is updated, otherwise a new
// condition is added.
//
// Arguments
//
//	kind:      type of condition
//	status:    status of the condition
//	reason:    one-word, CamelCase reason for the transition (optional)
//	message:   details about the transition (optional)
func (self *Volume) SetCondition(
	kind VolumeConditionType,
	status corev1.ConditionStatus,
	reason ConditionReason,
	message string,
) {
	now := metav1.Now()
	condition := VolumeCondition{
		Type:               kind,
		Status:             status,
		LastUpdateTime:     now,
		LastTransitionTime: now,
		Reason:             reason,
		Message:            message,
	}

	for idx, cond := range self.Status.Conditions {
		if cond.Type == kind {
			// Don't update timestamps if status hasn't changed.
			if cond.Status == condition.Status {
				condition.LastTransitionTime = cond.LastTransitionTime
				condition.LastUpdateTime = cond.LastUpdateTime
			}
			self.Status.Conditions[idx] = condition
			return
		}
	}
	self.Status.Conditions = append(self.Status.Conditions, condition)
}

// Get the condition identified by `kind` for the volume.
//
// Return `nil` if no such condition exists on the volume.
func (self *Volume) GetCondition(kind VolumeConditionType) *VolumeCondition {
	for _, cond := range self.Status.Conditions {
		if cond.Type == kind {
			return &cond
		}
	}
	return nil
}

// Return the volume phase, computed from the Ready condition.
func (self *Volume) ComputePhase() VolumePhase {
	if ready := self.GetCondition(VolumeReady); ready != nil {
		switch ready.Status {
		case corev1.ConditionTrue:
			return VolumeAvailable
		case corev1.ConditionFalse:
			return VolumeFailed
		case corev1.ConditionUnknown:
			if ready.Reason == ReasonPending {
				return VolumePending
			}
			return VolumeTerminating
		}
	}
	return ""
}

// Update the volume status to Failed phase.
//
// Arguments
//
//	reason:    the error code that triggered failure.
//	format:    the string format for the error message
//	args:      values used in the error message
func (self *Volume) SetFailedStatus(
	reason ConditionReason, format string, args ...interface{},
) {
	message := fmt.Sprintf(format, args...)

	// Don't overwrite `Job`: having JID around can help for debug.
	self.SetCondition(VolumeReady, corev1.ConditionFalse, reason, message)
}

// Update the volume status to Pending phase.
//
// Arguments
//
//	job: job in progress
func (self *Volume) SetPendingStatus(job string) {
	self.SetCondition(VolumeReady, corev1.ConditionUnknown, ReasonPending, "")
	self.Status.Job = job
}

// Update the volume status to Available phase.
func (self *Volume) SetAvailableStatus() {
	self.SetCondition(VolumeReady, corev1.ConditionTrue, "", "")
	self.Status.Job = ""
}

// Update the volume status to Terminating phase.
//
// Arguments
//
//	job: job in progress
func (self *Volume) SetTerminatingStatus(job string) {
	self.SetCondition(VolumeReady, corev1.ConditionUnknown, ReasonTerminating, "")
	self.Status.Job = job
}

// Check if a volume is valid.
func (self *Volume) IsValid() error {
	// Check if a type is specified.
	if self.Spec.SparseLoopDevice == nil &&
		self.Spec.RawBlockDevice == nil &&
		self.Spec.LVMLogicalVolume == nil {
		return errors.New("volume type not found in Volume Spec")
	}
	// Check if the size is strictly positive.
	if self.Spec.SparseLoopDevice != nil {
		if self.Spec.SparseLoopDevice.Size.Sign() <= 0 {
			return fmt.Errorf(
				"invalid SparseLoopDevice size (should be greater than 0): %s",
				self.Spec.SparseLoopDevice.Size.String(),
			)
		}
	} else if self.Spec.LVMLogicalVolume != nil {
		if self.Spec.LVMLogicalVolume.Size.Sign() <= 0 {
			return fmt.Errorf(
				"invalid LVM LogicalVolume size (should be greater than 0): %s",
				self.Spec.LVMLogicalVolume.Size.String(),
			)
		}
	}

	// Default to Filesystem when mode is not specified.
	if self.Spec.Mode == "" {
		self.Spec.Mode = corev1.PersistentVolumeFilesystem
	}

	return nil
}

// Check if a volume is in an unrecoverable state.
func (self *Volume) IsInUnrecoverableFailedState() *VolumeCondition {
	// Only `UnavailableError` is recoverable.
	if ready := self.GetCondition(VolumeReady); ready != nil {
		if ready.Status == corev1.ConditionFalse &&
			ready.Reason != ReasonUnavailableError {
			return ready
		}
	}
	return nil
}

func (self *Volume) IsFormatted() bool {
	return self.Spec.Mode == corev1.PersistentVolumeFilesystem
}

//+kubebuilder:object:root=true

// VolumeList contains a list of Volume
type VolumeList struct {
	metav1.TypeMeta `json:",inline"`
	metav1.ListMeta `json:"metadata,omitzero"`
	Items           []Volume `json:"items"`
}

func init() {
	SchemeBuilder.Register(func(s *runtime.Scheme) error {
		s.AddKnownTypes(SchemeGroupVersion, &Volume{}, &VolumeList{})
		return nil
	})
}
